# Skeddie MVP: expectations and architecture decisions

This document defines what the finished MVP must do, and the decisions that deliver it. Tests and commits refer to the numbers: **E** for backend expectations, **F** for the frontend, **AD** for architecture decisions. Update the status tags as work lands.

**Status tags:**
- **[done]** works today;
- **[partly done]** only part of it works today; its status note says which part;
- **[change]** exists but must change;
- **[new]** still to build;
- **[later]** deferred until after the lean end-to-end path (see Delivery).

**Lean path first.** The first goal is the shortest path an admin can use end to end:

> sign in → choose the season → set the scheduler options → build → see and adjust the schedule → publish

It must reliably produce schedules that keep every hard rule, are as fair as the solver can prove, and are fast. Everything else follows once that works.

## Who it's for

The target organization runs youth leagues with divisions of **8–12 teams**:
- Every pair of teams in a division meets **twice, and each team is home for one of those games**.
- Most games are on **weekends**, with a weeknight or two each week only when weekend capacity runs out.
- League leaders (organization admins) decide when games can be played and how often teams meet, then generate and manage the schedule.

## Part 1: Expectations

### A. Users and access
- **E1 [done]** Only organization admins use the MVP. Every action needs a signed-in admin of that organization, through an external OpenID Connect provider, to be chosen before launch.
- **E2 [done]** An admin can never read or change another organization's data. Both the API and the database enforce this.
- **E3 [later]** Admins manage their organization's admins, adding and removing them by email. An organization can never be left without an admin.
- **E4 [decision]** The platform operator creates organizations. That's outside the MVP's API.

### B. League setup (what leaders define)
- **E5 [later]** Organization settings: name and timezone.
- **E6 [later]** Venues and their fields, each field for one sport.
- **E7 [later]** Seasons: sport, start and end dates, and makeup weeks at the end.

  *Status for E5–E7: read through the API; created with `seed.py` or pgAdmin until Milestone 2.*
- **E8 [done]** Divisions:
  - a name;
  - how often teams meet: either *"meet each opponent N times"* (2 for the target league) or *"play G games"* for a partial season;
  - a weekly game cap per team;
  - whether back-to-back days are fine.

  *Status: set on the Setup screen (`PUT /orgs/{org}/divisions/{division}/rules`). Creating and renaming divisions waits for Milestone 2.*
- **E9 [later]** Teams in divisions, any size of 2 or more and typically 8–12. Coaches are assigned to teams, and one coach may coach several teams across divisions.
- **E10 [done]** **Game times.** For any set of fields and weekdays, leaders give a time window (for example Saturday and Sunday 9:00–19:00) and a game length. A window:
  - can be reserved for one division;
  - is marked **preferred**, or **fallback** (for example weeknights).

  *Status: added and removed on the Setup screen (`POST …/slot-rules` for fields × days; overlaps are refused).*
- **E11 [partly done]** Unavailability and blackouts:
  - for a team, a coach, a field, a venue, or the whole organization;
  - weekly, or on specific dates or date ranges;
  - for the whole day or a time window.

  *Status: whole-day organization days off (holidays) are set on the Setup screen. The engine already honours every kind; setting the others in the app waits for Milestone 2.*
- **E12 [done]** Editing game times and regenerating keeps the calendar in sync. New slots are created, and unbooked slots that no rule produces anymore are removed. Booked ones are flagged, not touched.

### C. Building the schedule
- **E13 [done]** Every team plays exactly the configured number of games. With "meet N times", every pair in a division meets exactly N times.
- **E14 [done, strict]** **Home and away.**
  - When a pair meets twice, **each team is home once and away once**.
  - For N meetings, each team hosts ⌊N/2⌋ or ⌈N/2⌉ of them.
  - Each team's season home and away counts differ by at most 1.
  - This still holds after manual moves and rainout rescheduling, because neither changes who is home.
- **E15 [done]** **Hard rules that are never broken:**
  - no team, coach, field or official is double-booked;
  - no game falls in a team's or coach's unavailability, or in a blackout;
  - the weekly cap and division-only windows hold;
  - every game is within the season, and outside the makeup window except for rainout makeups.
- **E16 [done]** **Soft goals, in order of weight:**
  1. Avoid same-day doubleheaders; they're allowed only when the calendar leaves no choice.
  2. Use preferred windows first, and fallback windows only when needed, **spread fairly across teams**.
  3. Avoid back-to-back days, but only in divisions that choose to.
  4. Pace each team's games evenly across the season.
- **E17 [done]** **Every run reports its quality:**
  - off-pace games;
  - same-day doubleheaders;
  - back-to-backs, in divisions that avoid them;
  - fallback games, and the most any one team has;
  - whether the schedule is proven optimal.
- **E18 [done]** An unschedulable season gets plain-language reasons, and nothing is saved.
- **E19 [done]** Runs work in the background, one at a time per season. A failed or interrupted run never leaves a half-written schedule.
- **E20 [done]** Re-running replaces Draft games and keeps Published ones.
- **E21 [done for the target league]** **Performance:** a balance of speed and fairness.
  - Within the default limit, the target league (about 400 games) gets a schedule that meets every hard rule, with **perfect pacing and the fewest possible weeknight games**.
  - **Default limit when a run doesn't set one:**
    - leagues of 200 games or more get **6 minutes**;
    - smaller leagues get **2 minutes**.
  - A run stops as soon as its schedule is proven best. An admin can set any limit up to 15 minutes.
  - Leagues of up to about 200 teams fit within that limit.

  *Decision: the faster schedule was not good enough, so the default for leagues this size became 6 minutes rather than tuning for speed. Measured on the seeded target league (Riverside, 410 games):*

  | Run | Weeknight games | Most for one team | Off-pace games | Proven best |
  | --- | --- | --- | --- | --- |
  | 60 s | 20 (the minimum) | 2 | 4 | no |
  | Default 6 minutes, on dev | 20 | 2 | 0 | no |
  | Run to completion, once | 20 | 1 | 0 | yes, after about 260 s |

  *Solve times vary from run to run, so 6 minutes doesn't guarantee the proven-best spread of at most 1 weeknight game per team. The largest league measured so far has 100 teams (25–31 s); 200 teams is not yet measured.*

### D. Managing the schedule
- **E22 [partly done]** **Working with games:**
  - admins list, move, cancel and publish games;
  - a move that would double-book someone is **refused**, naming who;
  - a move that breaks a policy rule (weekly cap, availability, blackout, makeup window) is **allowed but warned**.

  *Status: listing, moving, cancelling, publishing and the double-booking refusal work. The policy warnings come with the conflict inspector (E23).*
- **E23 [later]** **Conflict inspector:** an on-demand check of a season's current schedule against every hard rule and soft goal. Each problem names the games involved, and unscheduled games are listed.
- **E24 [later]** **Rainouts.** For a date or date range, optionally narrowed to some fields or a venue:
  - the displaced games are re-placed **without moving any other game**, using the makeup weeks if needed;
  - each keeps its matchup and home/away;
  - the rained-out window can optionally become a blackout;
  - any game that couldn't be placed is reported.

### E. Platform qualities
- **E25 [done]** The database enforces data integrity, through constraints, triggers and row-level security.
- **E26 [done]** Every schema change is a versioned migration in `packages/db/migrations`, and the dev database matches the repo.
- **E27 [change]** Automated tests cover every expectation, and CI runs them on every push and pull request.
- **E28 [later]** **Deployment:** the API runs as a container configured by environment variables. Production connects with a least-privilege database role.
- **E29 [change]** Every refusal says what to fix. Errors are readable 4xx messages, never raw constraint names.

### Not in the MVP
- practices;
- calendar feeds;
- assigning officials, by hand or automatically;
- access for coaches or parents, and notifications;
- organizations signing themselves up;
- home venues (home/away is a label, not a location);
- packing games of different lengths into one window;
- a multi-process job queue.

### F. Frontend (`apps/web`)
- **F1 [done]** **Sign-in.** Admins sign in, and the API token stays in an httpOnly cookie that browser scripts can't read.

  *Status: development sign-in with the dev key, for seeded admins. A real identity provider replaces only this piece before launch.*
- **F2 [done]** **Choosing a season.** The home page lists the organizations the admin runs and their seasons.
- **F3 [done]** **Scheduler options, visually.** The Setup screen covers:
  - each division's rules (E8);
  - weekly game times, grouped into windows, marked preferred or fallback, for all divisions or one (E10);
  - days off (E11).

  Every refusal shows the API's own words.
- **F4 [done]** **Building.** One button refreshes the slots and starts a run with the size-based time limit. The screen shows the run's progress, then its quality report in plain words, or the reasons a season can't be scheduled.
- **F5 [done]** **Day sheets.** The schedule is shown one week at a time. Each game day is a grid of start times by courts:
  - drafts are dashed, published games solid, and fallback times shaded;
  - a division or team can be highlighted.
- **F6 [done]** **Adjusting and publishing.**
  - Clicking a game moves it to an open slot or cancels it.
  - Slots where either team already plays are marked, and the API still refuses any double-booking.
  - The draft games are published with one confirmation.

## Part 2: Architecture decisions

- **AD1 Game counts (E8, E13).**
  - `divisions.meetings_per_opponent` sits next to `games_per_team`, and a CHECK stops both being set.
  - "Meet N times" generates N full circle-method round robins. "Play G games" keeps the current partial round robin.
- **AD2 Home/away (E14).**
  - At matchup generation, each pair's meetings split evenly, so a double round robin is exactly 1 and 1.
  - Pairs that meet an odd number of times get their extra home game from Euler-circuit balancing. That keeps each team's season within 1.
  - Within a pair, the host alternates in round order.
  - The validator treats the split as a hard rule, so a generated schedule that breaks it is never saved. The conflict inspector checks it too.
  - Moves never change who is home.
- **AD3 Preferred and fallback windows (E10, E16, E17).**
  - `slot_rules.is_fallback` marks a fallback window, and `time_slots.slot_rule_id` links each slot to its rule, so a slot's fallback flag comes from its rule.
  - The solver penalizes each fallback game, and minimizes the most fallback games any one team has, which keeps them fair.
  - Fallback and preferred slots at the same time are never merged into one block.
- **AD4 Rest (E8, E16).** `divisions.allow_back_to_back_days`, default false, decides whether the back-to-back penalty applies to that division's teams. Same-day doubleheaders keep the heaviest soft weight.
- **AD5 Slot sync (E12).** Slot generation links slots to their rules and deletes unbooked slots that no rule produces anymore. Booked stale slots are reported, not touched.
- **AD6 Setup API (E3, E5–E11, E29).**
  - **Milestone 1 (built):** `routers/setup.py` covers the season's setup read, division rules, game times, organization days off and the slot list, and `routers/account.py` serves `/me`. These routes need no new database privileges.
  - **Structure (Milestone 2):** routers by area (`league`, `people`, `availability`), sharing the org-admin dependency and a table that maps constraint names to readable messages.
  - **Bulk game times:** one request creates game-time rules for several fields × weekdays.
  - **Deletes** refuse with 409 if they would remove Published games.
  - **Admins:** a database trigger keeps at least one admin per organization.
  - **People by email:** a `SECURITY DEFINER` function, `ensure_user`, creates or links the user, because users span organizations and row security hides the others.
  - **Grants:** a migration adds only the database writes these routes need.
- **AD7 Conflict inspector (E22, E23).**
  - It's built on the independent validator.
  - It adds checks for blackouts, the makeup window, the home/away split and unscheduled games.
  - It returns structured violations (code, message, game ids).
  - The same code produces the warnings on manual moves.
- **AD8 Rainouts as a run mode (E24).**
  - Displaced games keep their records and lose their slots. Every other game becomes fixed, and the makeup window is allowed.
  - `schedule_runs.mode` is `full` or `reschedule`.
  - Optionally, a blackout row is added for the rained-out window.
- **AD9 Performance (E21).**
  - Round windows with an automatic fallback stay.
  - An acceptance test on the target league measures the solve time.
  - Any tuning is reported with numbers before it's made.
  - When a run sets no time limit, the limit follows league size: 6 minutes from 200 planned games, otherwise 2.
- **AD10 Container (E28).** A slim Python image running as a non-root user, with uvicorn. CI builds the image and checks `/health`.
- **AD11 Proof data (E13–E21).** The seed includes an organization shaped like the target league: divisions of 8, 10, 12 and 12 teams, a double round robin, weekend preferred windows and weeknight fallback windows.
- **AD12 Frontend (F1–F6).**
  - **Next.js as the backend for the browser:** pages and server actions run on the Next.js server and call the API with the token from an httpOnly cookie, so there's no CORS and no token in the browser.
  - **The API stays the only gatekeeper:** it checks the admin, and row security limits every call.
  - **Lean by design:**
    - plain Tailwind and native elements (`<dialog>`, forms), with no UI kit or calendar library;
    - pure helpers in `lib/`, unit-tested with Node's built-in test runner, so there are no new dependencies.
  - **Polling:** a small route handler reports a run's status; nothing needs a socket.

## Delivery

Each phase follows the same steps:
1. Write the migration, if any, which is run in pgAdmin.
2. Add tests, lint and docs.
3. Check it end to end on dev.
4. Commit.

| Phase | Covers | Migration | Status |
| --- | --- | --- | --- |
| 1. League structure | AD1–AD5, AD9, AD11 | `005_league_structure.sql` | Done |
| Milestone 1: lean end-to-end path | F1–F6, scheduler options in AD6, AD12 | none | Built and verified on dev |
| Milestone 2: league data entry | AD6 (seasons, courts, divisions, teams, coaches, admins; E3, E5–E7, E9, the rest of E11) | `006_setup_privileges.sql` | Not started |
| Conflict inspector and move warnings | AD7 (E22, E23) | — | Not started |
| Rainouts | AD8 (E24) | `007_rainouts.sql` | Not started |
| Identity provider and container | F1 for production, AD10 (E28) | — | Not started |
