# Skeddie

Automated, constraint-based scheduling for youth sports leagues.

League leaders often spend hours in spreadsheet meetings fitting games around gyms, coaches, holidays and school breaks, and still end up with double-bookings. Skeddie replaces that with an optimizer. Admins describe their league (divisions, teams, gyms, available times and blackout dates), and Skeddie generates a fair, conflict-free schedule.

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
