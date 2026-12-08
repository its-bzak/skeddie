# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What Skeddie is

Skeddie is constraint-based scheduling software for youth sports leagues. League leaders currently build schedules by hand in spreadsheet meetings that take hours and still produce double-bookings. Skeddie replaces that with an optimizer: an admin describes the league, and Skeddie generates a fair, conflict-free schedule.

- **Users:** organization admins (league leaders). Coaches and parents come much later, if at all.
- **First real customer:** a youth **basketball** league. Its venues are gyms, and a gym may have more than one court.

## Reference scenario

The first customer's league is the benchmark. **Every value below is an organization or division setting chosen by the admin. Never hard-code it.**

- **Divisions:** usually 8–12 teams each. Any count of 2 or more must work.
- **Meetings:** every pair of teams in a division meets twice, and each team is home once and away once. The number of meetings per opponent is a setting; with an odd number, home games split as evenly as possible.
- **Weekends:** most games are on Saturdays and Sundays.
- **Weeknights:** a few games, roughly 1–2 teams per division per week, go on weeknights. Weeknights are used only when weekend capacity runs out, and spread fairly across teams.
- **Season:** a custom date range per season, for example **Nov 28 – Mar 7**.
- **Unavailable time, all honored as hard rules:**
  - holidays;
  - school vacation weeks and other breaks;
  - one-off blackout dates;
  - days when a gym is taken by a non-basketball event. These belong to a specific gym or court, not the whole league.

### Rules the schedule must satisfy

- **Hard rules, never broken:**
  - no team, coach or court is double-booked;
  - every blackout and unavailability is honored;
  - each team plays exactly its configured games, with the home/away split above;
  - every game falls inside the season's date range;
  - every game uses an available time on an available court.
- **Soft goals, optimized:**
  - prefer weekend times over weeknights;
  - keep weeknight games to the allowance and spread them fairly;
  - avoid a team playing twice on one day;
  - pace each team's games evenly across the season.

### Later, not now

- **Travel between gyms.** A coach of several teams may play at two different gyms on the same day only if the games are far enough apart to make the drive. That will need distances or travel times between gyms. Design the data model so this can be added, but don't build it yet.

## Status

The project is being rebuilt in small vertical slices.

| Slice | What it adds | Status |
| --- | --- | --- |
| 1. Engine core | League file → valid schedule on the command line; hard rules only | Done |
| 2. Blackouts and unavailability | Holidays, school breaks, one-off dates, gym- or court-specific days | Done |
| 3. Soft goals | Weekends first, a weeknight allowance spread fairly, no doubleheaders, even pacing, a quality report | Done |
| 4. Coaches | Coaches shared across teams; team and division unavailability | Next (proposed) |
| 5. Persistence | Postgres; timezones converted to UTC | Proposed |
| 6. Admin UI | Next.js | Proposed |

The first version is archived on the branch `archive/v1` (tag `v1-archive`):
- **Read one file:** `git show v1-archive:<path>`.
- **List files:** `git ls-tree -r --name-only v1-archive`.

## Commands

The engine lives in `apps/solver`, using Python 3.14. It isn't an installed package (`pyproject.toml` only configures the tools), so run these from that folder:

```powershell
python -m venv venv; .\venv\Scripts\python.exe -m pip install -r requirements.txt   # once
.\venv\Scripts\python.exe -m engine examples\sample_league.json      # schedule a league file
.\venv\Scripts\python.exe -m engine examples\sample_league.json --time-limit 120   # limit in seconds (default 60; 300 from 200 games)
.\venv\Scripts\python.exe -m engine examples\benchmark_league.json   # the 410-game benchmark (5 minutes)
.\venv\Scripts\python.exe -m pytest                                  # all tests (about 2 s)
.\venv\Scripts\python.exe -m pytest tests\test_solver.py -v          # one file
.\venv\Scripts\python.exe -m pytest -k weekly_cap                    # tests whose name matches
.\venv\Scripts\ruff.exe check .                                      # lint (correctness rules, 120 columns)
```

**CLI exit codes:**
- 0: scheduled;
- 1: the league can't be scheduled as configured, with the reasons printed. This includes running out of time before any schedule is found; a schedule found by the time limit exits 0 and is reported as not proven best;
- 2: the league file is missing or invalid.

The schedule goes to stdout; reasons and errors go to stderr.

CI (`.github/workflows/ci.yml`) runs ruff and pytest on every push to `main` and on every pull request.

## Engine architecture (`apps/solver/engine/`)

The pipeline is in `schedule.py`:

league file (`config.py`) → games (`matchups.py`) → slots (`slots.py`) → `precheck.py` → `solver.py` → `validate.py` → `quality.py`

- **Every rule is a setting.**
  - `config.py` defines the league file with Pydantic models. `extra="forbid"` rejects unknown keys, so an unsupported setting fails loudly.
  - The organization's `rules` are defaults, and a division's `rules` override them. An override of `null` removes the default, for example the weekly cap.
  - Always read rules through `League.effective_rules(division)`.
  - A new rule needs:
    - its key in `OrganizationRules`, `DivisionRules` and `EffectiveRules` (all three reject unknown keys, so leaving it out of `EffectiveRules` makes `effective_rules()` raise);
    - nothing extra to pass it on: `solve()` already receives each division's `EffectiveRules` (plain values, not the `League`);
    - its enforcement in `solver.py`, an independent check in `validate.py`, and a precheck message where one is possible;
    - a row in the README's table of league-file fields.
  - A new soft goal needs:
    - an objective term in `solver.py`, in the right tier, with `Weights` updated so the tiers still dominate;
    - a measure in `quality.py` and a line in the command line's report;
    - a test on a small league that forces the trade-off.
- **Teams** are named uniquely only within a division, so code keys a team as `(division, team)`.
- **Games:** every `Game` has a `round` from the circle method, and each team plays at most once per round. The solver's round windows use it.
- **Time:**
  - It's local wall-clock time: plain `datetime`s with no timezone, in half-open `[start, end)` intervals.
  - Weeks run Monday to Sunday (`slots.week_of`).
  - A weeknight is Monday to Friday (`slots.is_weeknight`).
- **Blackouts** (`season.blackouts`) are applied in `slots.py`: `generate_slots` drops every slot a blackout touches, so the solver never sees blocked times. Unavailability for one team or division can't work this way, because divisions share slots; it will need a solver constraint.
- **Solver:**
  - Slots with the same start and end are merged into time blocks, with a capacity equal to the court count, and courts are handed out after solving.
  - A team can't be in two overlapping games: for each distinct start time, the solver allows at most one of the team's games in the blocks covering that moment. This is exact for any mix of game lengths.
  - **The objective** has three tiers, heaviest first:
    1. doubleheaders;
    2. weeknight games, games over a division's weekly allowance, and each division's most weeknight games for one team;
    3. off-pace games.

    `Weights.for_checkpoints` makes one unit of a tier cost more than moving a single game can save in all lower tiers together, so one weighted solve keeps the order.
  - **Pacing** is defined once in `quality.py` (`pace_weeks`, `pace_band`) and imported by the solver, so the objective and the report can't disagree. Pace weeks are the weeks with a weekend slot, so a week left with only weeknights doesn't pull games onto weeknights.
  - **Round windows** come first. Each game may only use the weeks of its round's share of the pace weeks, with no slack.
    - If that model has no schedule, the full model runs for the rest of the time.
    - If it finishes early without a perfect score, the full model continues from its schedule, using it as a hint, to improve it and prove it best.
    - A windowed schedule counts as proven best only with a score of 0.
  - **Settings, measured on the benchmark:**
    - presolve off;
    - 8 workers;
    - no round-window slack;
    - a default time limit of 60 s, or 300 s from 200 games. The limit includes model building.

    The commit `perf(engine): search round windows first` has the numbers. Measure again on the benchmark before changing any of them.
  - **Benchmark at the default 5 minutes:**
    - no doubleheaders;
    - the minimum of 20 weeknight games, with at most 1–2 for one team (it varies by run) and none over the allowance;
    - no off-pace games.

    It is never proven best in that time.
- **Validation:** `validate.py` shares no logic with the solver, `matchups.py` or the blackout filter in `slots.py`. It also checks that every game is inside a game window and outside every blackout. If the output fails it, `schedule_league` raises `ScheduleIntegrityError`, which means an engine bug, never a user error.
- **Tests:** `tests/leagues.py` builds a small league as a dict, so tests change one setting at a time. Only one test runs the full sample, in about 0.5 s. The benchmark isn't part of the test suite; run it from the command line.

## Lessons from v1

**Worth reusing.** Read these from the archive when a slice needs them; don't bring them back wholesale.

| Idea | Where in the archive |
| --- | --- |
| Google OR-Tools CP-SAT as the solver. Identical courts at the same time are merged into one "time block" with a capacity, which removes symmetry and shrinks the search a lot. | `apps/solver/services/scheduler.py` |
| Round robins by the circle method, with each pair's meetings split evenly between home and away. | `apps/solver/services/matchups.py` |
| An independent validator that re-checks every hard rule on the solver's output before anything is saved. | `apps/solver/services/validate.py` |
| The engine works on plain data loaded from the database once, so it can be unit-tested without a database. | `apps/solver/services/problem.py` |
| Postgres exclusion constraints on booking tables that make double-booking impossible, even if application code is wrong. | `packages/db/migrations/001_integrity.sql` |
| Versioned SQL migrations as the single source of truth for the schema. | `packages/db/migrations/` |
| Times stored as timezone-aware UTC, with half-open `[start, end)` intervals. Local times use the organization's timezone, which stays safe across daylight-saving changes. | `apps/solver/services/timeutil.py`, `slot_carver.py` |
| Measured on a 410-game league: a 6-minute solve reached the fewest possible weeknight games and perfect pacing. | `docs/MVP.md` (E21) |

**What made v1 hard to continue.** A lot of infrastructure was built before an admin could even enter league data in the app:
- OIDC sign-in;
- multi-tenant Postgres row-level security;
- background solver runs;
- a full admin UI.

The docs also sprawled into several overlapping files. This time, add infrastructure only when the current slice needs it.

## How we build

- **Vertical slices.** Each slice is small, has tests, and can be run end to end. Finish one before starting the next.
- **Stack, carried over from v1 unless decided otherwise:**
  - Python with FastAPI and OR-Tools for the engine and API;
  - PostgreSQL;
  - Next.js for the admin UI.

  Add each piece only when a slice needs it.
- **Keep the engine pure.** It takes plain data in and returns a schedule, and the database and HTTP layers stay outside it.
- **Keep this file current.** When a slice lands, update the slice table, the commands and any architecture that spans files.

## Conventions

- **Plan before implementing.** Agree on a plan before writing code. Read and understand the code you'll change, and state the trade-offs of a choice before making it.
- **Development environment:** Windows with PowerShell. Give commands in PowerShell syntax.
- **Branches:** never push directly to `main`, and never commit to it.
  - Every feature, fix or other change gets its own branch off `main`, named after its type: `feat/…`, `fix/…`, `chore/…`, `docs/…`.
  - Work reaches `main` only through a pull request.
- **Commits:** Conventional Commits (`feat`, `fix`, `refactor`, `test`, `docs`, `chore`, …), in the imperative mood, one logical change each.
  - Never commit, push or deploy unless asked.
  - Never commit `.env` or other secrets.
- **Scope:** keep changes to the current slice. Prefer the simplest thing that fully works, and don't add dependencies or abstractions before they're needed.
