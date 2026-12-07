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

The project is restarting from a skeleton and will be rebuilt in small vertical slices.

The first version is archived on the branch `archive/v1` (tag `v1-archive`):
- **Read one file:** `git show v1-archive:<path>`.
- **List files:** `git ls-tree -r --name-only v1-archive`.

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
- **Proposed first slice (not yet agreed):** generate the matchups and solve a schedule for one division on in-memory data:
  - teams, courts and available times go in;
  - out comes a schedule that meets the hard rules above;
  - it's covered by tests.
- **Keep this file current.** When a slice lands, add its commands (run, test, lint) and any architecture that spans files. There are no commands yet.

## Conventions

- **Development environment:** Windows with PowerShell. Give commands in PowerShell syntax.
- **Branches:** never push directly to `main`, and never commit to it.
  - Every feature, fix or other change gets its own branch off `main`, named after its type: `feat/…`, `fix/…`, `chore/…`, `docs/…`.
  - Work reaches `main` only through a pull request.
- **Commits:** Conventional Commits (`feat`, `fix`, `refactor`, `test`, `docs`, `chore`, …), in the imperative mood, one logical change each.
  - Never commit, push or deploy unless asked.
  - Never commit `.env` or other secrets.
- **Scope:** keep changes to the current slice. Prefer the simplest thing that fully works, and don't add dependencies or abstractions before they're needed.
