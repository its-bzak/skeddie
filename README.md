# Skeddie

Automated, constraint-based scheduling for youth sports leagues.

League leaders often spend hours in spreadsheet meetings fitting games around gyms, coaches, holidays and school breaks, and still end up with double-bookings. Skeddie replaces that with an optimizer. Admins describe their league (divisions, teams, gyms, available times and blackout dates), and Skeddie generates a fair, conflict-free schedule.

## Try the engine

The scheduling engine runs from the command line on a league file. From `apps/solver`, in PowerShell:

```powershell
python -m venv venv; .\venv\Scripts\python.exe -m pip install -r requirements.txt   # once
.\venv\Scripts\python.exe -m engine examples\sample_league.json
.\venv\Scripts\python.exe -m pytest
```

It prints every game by date, with the home team first.

The example league, [`apps/solver/examples/sample_league.json`](apps/solver/examples/sample_league.json), has two divisions of 8 and 10 teams. Every pair of teams meets twice, at one gym with two courts, on weekends from Nov 28 to Mar 7. Its fields:

| Field | Meaning |
| --- | --- |
| `organization.rules` | Defaults for every division. `meetings_per_opponent` is how many times each pair of teams meets; with 2, each team is home once. `max_games_per_week` is the most games a team may play in one Monday–Sunday week; leave it out for no cap. |
| `organization.gyms` | Each gym and the names of its courts. |
| `season.start_date`, `season.end_date` | The first and last day games may be played. |
| `season.game_windows` | When games can be played. Each window gives the `days` (`"Mon"` … `"Sun"`), the `start` and `end` time, the `game_length_minutes`, the `gym`, and optionally which `courts` (all of them if left out). |
| `season.divisions` | Each division's `name` and `teams`, plus an optional `rules` object that overrides the organization's defaults for that division. Setting a rule to `null` removes the default, for example the weekly cap. |

Unknown fields are rejected rather than ignored, so a setting the engine doesn't support yet fails with a clear message.

Not handled yet:
- blackout dates;
- coaches;
- preferring weekends over weeknights;
- spreading games evenly.

So a schedule is valid, but games may bunch up. See [CLAUDE.md](CLAUDE.md) for the plan.

## Status

Skeddie is being rebuilt from scratch, one small, tested slice at a time. See [CLAUDE.md](CLAUDE.md) for the requirements and the plan.

The first version is archived in this repository. It includes a working solver, an API and an admin web app.

- **Branch:** `archive/v1`.
- **Tag:** `v1-archive`.

To read it:

```powershell
git show v1-archive:apps/solver/services/matchups.py   # print one file
git switch archive/v1                                  # check out the whole archive
```
