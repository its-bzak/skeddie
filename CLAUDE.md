# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

Skeddie is a constraint-based scheduler for youth sports leagues. It's a monorepo with three parts:

- `apps/solver`: the FastAPI API and the Google OR-Tools CP-SAT engine. Python 3.14.
- `apps/web`: the Next.js 16 admin app.
- `packages/db/migrations`: the PostgreSQL 18 schema, as versioned SQL.

General repository rules (Conventional Commits, no commits or pushes unless asked, the workflow) are in `AGENTS.MD`.

`docs/MVP.md` is the spec. Its expectation IDs (**E**n backend, **F**n frontend, **AD**n architecture decisions) are cited in code, tests and commits. When work lands, update the status tags there, as well as any README the change affects (root, `apps/web/README.md`, `packages/db/README.md`).

## Commands

The dev machine is Windows, so these are PowerShell commands. The solver commands use the project venv and run from `apps/solver`:

```powershell
.\venv\Scripts\python.exe -m pytest                                      # whole suite, about 1 min, needs Postgres
.\venv\Scripts\python.exe -m pytest tests\test_scheduler.py -v           # one file
.\venv\Scripts\python.exe -m pytest tests\test_api.py::test_some_name    # one test
.\venv\Scripts\python.exe -m pytest -k makeup                            # tests whose name matches
.\venv\Scripts\ruff.exe check .                                          # lint (correctness rules only, 120 cols)
.\venv\Scripts\python.exe -m uvicorn main:app --port 8000                # run the API
.\venv\Scripts\python.exe scripts\dev_auth.py keys                       # once: paste the AUTH_* lines into the repo-root .env
.\venv\Scripts\python.exe scripts\dev_auth.py token riley@riversideyouth.example.com   # a 1-hour bearer token
```

The web commands run from `apps/web`. Copy `.env.example` to `.env.local` once before the first run:

```powershell
npm run dev                        # http://localhost:3000; needs the API running with the dev AUTH_* settings
npm test                           # node --test lib/*.test.ts
node --test lib/format.test.ts     # one test file
npm run lint
npm run build                      # includes the TypeScript check
```

CI (`.github/workflows/ci.yml`) runs on every push and pull request:
- **Solver:** `ruff check .`, then the migrations with psql (`ON_ERROR_STOP`), then `pytest`.
- **Web:** `npm ci`, lint, test and build.

Local Postgres: `docker compose up db`. A fresh volume applies every migration in name order. Don't run the compose `solver` service: `apps/solver/Dockerfile` is still empty (AD10 is not built yet).

## Configuration

- The API reads the repo-root `.env`: `DATABASE_URL` and the `AUTH_ISSUER`, `AUTH_AUDIENCE` and `AUTH_JWKS_URL` settings. Without the first two `AUTH_*` values, every organization route returns 503.
- The web app reads `apps/web/.env.local`. Its `AUTH_ISSUER` and `AUTH_AUDIENCE` must match the API's.
- `apps/solver/requirements.txt` is UTF-16 encoded. Keep that encoding when you edit it.

## Tests

- **DB tests:** each pytest session drops and rebuilds `skeddie_test`:
  - It goes on the server in `DATABASE_URL`, or uses `TEST_DATABASE_URL` if that is set.
  - It is built from `packages/db/migrations/*.sql` in order, then `seed.py` loads the demo data.
  - `conftest.py` refuses any database whose name doesn't end in `_test`.
  - DB tests are skipped when no database URL is set.
- **Isolation:** the `db` fixture wraps each test in an outer transaction that is rolled back. Inside it, `commit()` only releases a savepoint.
- **API tests** build a `TestClient` and set `app.dependency_overrides` for three dependencies:
  - `get_db` gets the test session;
  - `get_token_verifier` gets the locally signed RSA verifier;
  - `get_run_submitter` runs scheduling runs inline instead of on the background thread.

  Mint tokens with the `issue_token` fixture.
- **Database rejections:** assert them with `tests/helpers.py::rejected(db, sqlstate, constraint)`.
- **Warnings:** `pytest.ini` turns SQLAlchemy `SAWarning` into errors.
- **Pure engine tests** (matchups, the solver on hand-built `Problem`s) need no database.
- **Seed admins for manual checks:**
  - `riley@riversideyouth.example.com`: the target league, season "Spring 2027";
  - `dan@dansorg.example.com`;
  - `admin@eastonyouth.example.com`.

## Architecture

### The database is the final guarantee

`packages/db/migrations/` is the schema source of truth. `models.py` only mirrors it; never call `create_all()`.

- **No double-booking.** Triggers maintain the `team_bookings`, `coach_bookings` and `official_bookings` tables and reject any direct write to them. Exclusion constraints on those tables block double-booking.
- **No cross-organization references.** Composite foreign keys stop rows from pointing into another organization, season or division.
- **The application trusts the database.** It writes rows and lets the database reject conflicts.
- **Readable refusals (E29).** Rejections a user can trigger are turned into sentences by `_conflict_message` in `routers/scheduling.py`, which maps constraint names to messages. Add a mapping when you add a constraint users can hit; raw constraint names must never reach users.

To change the schema:
1. Add the next numbered `NNN_name.sql`, wrapped in `BEGIN; … COMMIT;` and ending with `INSERT INTO schema_migrations (version) VALUES ('NNN_name');`.
2. Mirror the change in `models.py`.
3. Run pytest; it rebuilds the test database from the migrations.

The dev database is migrated by hand in pgAdmin. Never run `000_baseline.sql` there.

### Multi-tenancy is Postgres row-level security, not app code

`auth.current_user` handles sign-in:
1. It verifies the OIDC JWT (asymmetric algorithms only).
2. It maps issuer and subject to a user through the `SECURITY DEFINER` function `resolve_user`. A first sign-in links by verified email; there's no self-signup.

The org routers attach `auth.org_admin_db` as a router-level dependency. It does three things:
1. It calls `database.scope_session`, which re-applies `SET LOCAL ROLE skeddie_app` and `skeddie.user_id` at the start of every transaction (an `after_begin` listener).
2. It checks admin membership and returns 403 if the caller isn't an admin.
3. Route handlers just declare `db: Session = Depends(get_db)`. FastAPI caches dependencies per request, so they get that same scoped session.

Under this scheme:
- Rows of another organization are invisible, so they surface as 404s.
- Every new table needs `ENABLE ROW LEVEL SECURITY`, a policy and `GRANT`s to `skeddie_app` (follow `004_row_security.sql`). `test_row_security.py` fails otherwise.
- Superusers and the table owner bypass RLS. That's why local dev can connect as `postgres`: every request still switches roles.

### Scheduling pipeline (`apps/solver/services/`)

`persist.schedule_season` runs the whole build in one transaction:

`lock_season` → delete the season's Draft games → `load_problem` → `matchups` → `precheck` → `scheduler.solve` → `validate` → insert Draft events and link them to their slots.

- **Data:** `load_problem` turns the database rows into plain dataclasses. Everything after it is database-free and unit-testable.
- **Transaction:** the caller owns it. It commits when `outcome.ok` and otherwise rolls back, which also restores the deleted Drafts.
- **Validation:** `validate.py` re-checks every hard rule independently. If it fails, that's a solver bug (`ScheduleIntegrityError`) and nothing is saved.
- **Solver model:** it works on "time blocks" (interchangeable courts collapsed into one block whose capacity is the court count). It first solves within round windows, and if that model is infeasible or times out, re-solves without them.
- **Tuning:** soft-goal weights and window slack are constants at the top of `scheduler.py`.
- **Time:**
  - Instants are timezone-aware UTC with half-open `[start, end)` intervals.
  - Local times use `organizations.timezone`.
  - `day_of_week` runs from 0 = Monday.
- **Slots:** `slot_carver.py` generates `time_slots` from `slot_rules` and keeps them in sync. It deletes unbooked slots that no rule produces anymore and reports booked ones. The web app's Build button always calls `slots/generate`, then starts a run.
- **Re-runs:** a run replaces Draft games and keeps Published ones.

### Background runs

- **Starting a run:** `POST …/schedule-runs` inserts a `schedule_runs` row.
  - A partial unique index allows only one queued or running run per season. A second request gets 409 with the active `run_id`.
  - The route submits the run to a single-worker `ThreadPoolExecutor` inside the API process.
- **The worker:** it opens its own `SessionLocal`, scoped to the admin who requested the run.
- **Restarts:** on startup, `main.py`'s lifespan marks any queued or running runs as errors (`fail_interrupted_runs`).
- **Default time limit:** it depends on the planned game count; see `services/runs.py`.

### Web app (`apps/web`)

- **This Next.js has breaking changes from what you know.** Before writing Next code, read the relevant guide in `apps/web/node_modules/next/dist/docs/`. Examples:
  - `refresh` comes from `next/cache`;
  - `RouteContext` and `LayoutProps` are global types;
  - `cacheComponents` is on, so anything that reads the session cookie must render inside `<Suspense>`.

  `next dev` re-adds the Next.js block in `apps/web/AGENTS.md`.
- **Backend-for-frontend:**
  - Every API call goes through `lib/api.ts` (`server-only`), using the token in the httpOnly `skeddie_token` cookie. No token or CORS is involved in the browser.
  - Mutations are server actions in `actions.ts` files.
  - The only route handler is `app/api/runs/[orgId]/[runId]`, which run progress polls.
- **The web app adds no authorization; the API decides.** `ApiError.message` carries the API's own `detail` text, which the UI shows as is.
- **Testable helpers:** pure helpers live in `lib/` and are tested with `node:test`, with no test framework.
  - Helpers under test can't import `server-only` modules or `@/` aliases.
  - Value imports need explicit `.ts` extensions; type-only imports can omit them.
- **No UI kit:** use plain Tailwind and native elements (`<dialog>`, forms). Shared class strings are in `components/styles.ts`.
- **Dev sign-in:** `lib/dev-token.ts` mirrors `apps/solver/scripts/dev_auth.py`. A real identity provider will replace only the sign-in page and that file.
