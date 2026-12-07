# Database migrations

`migrations/` is the source of truth for the schema. `apps/solver/models.py` mirrors it for the ORM and is never used to create tables.

## Workflow

1. Write a new numbered file such as `003_something.sql`, wrapped in `BEGIN; … COMMIT;`. End it with `INSERT INTO schema_migrations (version) VALUES ('003_something');`.
2. Run it on the dev database in a pgAdmin Query Tool. If it fails, the whole transaction rolls back; run `ROLLBACK;` if pgAdmin says the transaction is aborted.
3. Copy the change into `models.py`.
4. Run `python -m pytest` in `apps/solver`. The tests rebuild `skeddie_test` from these files, so a mistake in the SQL shows up there too.

`SELECT * FROM schema_migrations;` shows which files a database has.

## Where these files run

- **Dev database:** run by hand in pgAdmin. Never run `000_baseline.sql` there: it is a snapshot of the schema that database already has.
- **Fresh Docker volume:** docker-compose mounts this folder as `/docker-entrypoint-initdb.d`, so Postgres applies every file in name order the first time the volume is created.
- **Tests and CI:** `apps/solver/tests/conftest.py` drops and recreates `skeddie_test`, then applies every file in order.

## What the database guarantees (001_integrity)

- **No double-booking.**
  - A field can't have overlapping slots.
  - A team, coach or official can't be in two overlapping non-cancelled games. The guard is the `team_bookings`, `coach_bookings` and `official_bookings` tables.
  - Triggers maintain those booking tables, and they reject any direct write.
- **No cross-references.** Composite foreign keys stop a row from pointing into another organization, season or division.
  - Example: both teams of a game must be in the game's division.
- **Swaps.** Two games can trade slots inside one transaction after `SET CONSTRAINTS ALL DEFERRED`.

## Unavailability, blackouts and the makeup window (002_engine_inputs)

- **Who or what is unavailable.** `target_type` decides it, and exactly the matching column must be set; the database enforces this.

  | `target_type` | Column set | Meaning |
  | --- | --- | --- |
  | `team`, `coach`, `official` | `team_id`, `coach_id`, `official_id` | That team or person can't play |
  | `field`, `venue` | `field_id`, `venue_id` | No games on that field, or on any field of that venue |
  | `organization` | none | No games on any field of the organization |

  The target must belong to the row's organization. Deleting the target deletes its unavailability rows.
- **When.**
  - A weekly row uses `day_of_week`: 0 = Monday … 6 = Sunday.
  - A dated row uses `specific_date`, and optionally `end_date` for a range of days, inclusive.
  - Times are local to the organization's timezone. Leave both `start_time` and `end_time` NULL to cover the whole day.
- **Makeup window.**
  - `seasons.makeup_weeks` keeps the last `7 × makeup_weeks` days of the season free of scheduled games.
  - Slots are still generated in that window, so they're there for rainout makeups.
  - The default is 0, which means no makeup window.

Example: close every court on Memorial Day.

```sql
INSERT INTO unavailabilities (organization_id, target_type, specific_date, reason)
VALUES ('<organization id>', 'organization', '2027-05-31', 'Memorial Day');
```

## Scheduling runs (003_schedule_runs)

- **What a run is.** One row in `schedule_runs` for each request to build a season's schedule. The solver works in the background and records the result on the row.
- **Statuses.** `queued` → `running` → `scheduled`, `precheck_failed`, `infeasible`, `timeout` or `error`.
  - A finished run also stores its `issues` and, if scheduled, its `quality`: off-pace games, same-day doubles, back-to-backs, and whether it's proven optimal.
- **One at a time.** The database allows at most one `queued` or `running` run per season, so two admins can't start competing solves.
- **Restarts.** Runs execute inside the API process, so a restart interrupts them. On startup, any run left `queued` or `running` is marked `error`, and you start a new one.

## Sign-in and row-level security (004_row_security)

- **Who is calling.** `users.auth_issuer` and `users.auth_subject` hold the identity provider's stable id for a person. They're set on first sign-in, when the provider's verified email matches an existing user. There's no self-signup: add people as users (and admins) first.
- **The application role.**
  - The API runs every transaction as the role `skeddie_app`, with `SET LOCAL ROLE`, and records the signed-in user in `skeddie.user_id`. Both reset at the end of each transaction.
  - Row-level security policies on every organization table limit `skeddie_app` to the organizations that user administers, for both reads and writes.
  - With no user set, `skeddie_app` sees nothing.
- **What deliberately bypasses it.** These `SECURITY DEFINER` functions run with their owner's rights:
  - `resolve_user`, which maps a sign-in to a user;
  - `fail_interrupted_runs`, the startup recovery;
  - `app_admin_org_ids`, which the policies use;
  - the booking-sync functions, because the triggers maintain bookings that `skeddie_app` can't write.
- **Superusers bypass row security entirely.** So does the owner of the tables, the role that runs these migrations. Use those roles only for migrations and pgAdmin, never for the API.
- **Production.** Connect the API with a login role that can only become `skeddie_app`:

  ```sql
  CREATE ROLE skeddie_api LOGIN PASSWORD '<strong password>' IN ROLE skeddie_app;
  ```

  Then set `DATABASE_URL` to use `skeddie_api`. In local development the API can connect as `postgres`, because it switches to `skeddie_app` for every request anyway.
- **New tables.** Every new table needs row security and a policy, unless it holds shared reference data like `sports`. A test fails if one is missing.

## League structure (005_league_structure)

- **How often teams meet.** A division sets **one** of these; the database refuses both at once:
  - `meetings_per_opponent`: every pair meets N times. 2 means a double round robin.
  - `games_per_team`: each team plays G games, a partial round robin.

  Whenever two teams meet more than once, each hosts its share; in a double round robin, each hosts exactly once.
- **Rest.** `divisions.allow_back_to_back_days` is false by default, which means games on consecutive days are avoided where possible. Set it to true for weekend leagues that play Saturday and Sunday.
- **Fallback game times.** `slot_rules.is_fallback` marks a window, such as weeknights, that is used only when the preferred windows run out. Fallback games are spread fairly across teams.
- **Slots know their rule.**
  - `time_slots.slot_rule_id` records the rule that produced each slot, and a slot can only point at a rule from its own season.
  - Slots created before 005 are linked the next time slots are generated.

## Scheduler settings

Settings stored as database rows are re-read at the start of every run. Change the row, then start a new run; editing a row never reschedules on its own. A new run replaces the Draft games and keeps the Published ones.

The web app's **Setup** screen edits the division rules, the game times (`slot_rules`) and whole-day organization days off. **Build schedule** regenerates the slots before every run. The other rows below are still edited in pgAdmin.

| What | Where |
| --- | --- |
| How often teams meet | `divisions.meetings_per_opponent` or `divisions.games_per_team` (one, not both) |
| Most games per team in one Monday–Sunday week | `divisions.max_games_per_week` (NULL = no cap) |
| Whether games on consecutive days are fine | `divisions.allow_back_to_back_days` |
| Season dates and makeup window | `seasons.start_date`, `seasons.end_date`, `seasons.makeup_weeks` |
| Who or what is unavailable, and blackouts | `unavailabilities` |
| Local timezone for every time above | `organizations.timezone` |
| When fields are open, and which windows are fallback | `slot_rules` (`is_fallback`); regenerate slots after changing them |
| How long one run may take | `time_limit_seconds` when starting a run (1–900). If omitted: 120 s for leagues under 200 games, 360 s from 200 games. A run stops early once its schedule is proven best. |
| Soft-goal weights, round-window slack, solver tuning | Constants at the top of `apps/solver/services/scheduler.py`; a code change |

**Generating slots keeps them in sync with the rules.** Each run:
- creates the slots the rules call for;
- deletes free slots that no rule produces anymore (because a rule was removed or shortened, or a blackout was added);
- reports slots that no rule produces but that still hold a game. Move or cancel those games, then generate again.
