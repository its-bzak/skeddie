"""How good a finished schedule is, measured against the engine's soft goals.

Measured from the schedule itself rather than read from the solver's
objective, so the numbers mean the same thing however the schedule was found.

The pacing definition lives here once, and the solver builds its pacing goal
from the same helpers, so the report and the objective cannot disagree.

Pacing is measured in "pace weeks": the Monday-Sunday weeks that have a
weekend slot. A week left with only weeknights (for example by a holiday
blackout) does not raise the target, so pacing never pushes games onto
weeknights. Games in such a week count toward the next checkpoint.
"""

from collections import Counter, defaultdict
from dataclasses import dataclass

from engine.config import EffectiveRules
from engine.matchups import Game
from engine.slots import Slot, is_weeknight, week_of

Week = tuple[int, int]  # (ISO year, ISO week), as slots.week_of returns


@dataclass(frozen=True)
class ScheduleQuality:
    # Extra games a team plays on a day it already plays.
    doubleheaders: int
    weeknight_games: int
    most_weeknight_games_for_one_team: int
    # Weeknight games beyond each division's weekly allowance, over every division and week.
    games_over_weeknight_allowance: int
    # Games a team is ahead of or behind an even pace, summed over every team and checkpoint.
    off_pace_games: int
    # The solver proved no better schedule exists.
    proven_best: bool


def pace_weeks(slots: list[Slot]) -> list[Week]:
    """The weeks pace is measured in: those with a weekend slot, or every week with a slot if none has one."""
    weekend = {week_of(slot.start.date()) for slot in slots if not is_weeknight(slot)}
    return sorted(weekend or {week_of(slot.start.date()) for slot in slots})


def pace_band(games: int, checkpoint: int, weeks: int) -> tuple[int, int]:
    """Fewest and most games a team should have played after `checkpoint` of `weeks` pace weeks to be on pace."""
    return games * checkpoint // weeks, -(-games * checkpoint // weeks)


def measure(
    games: list[Game],
    assignment: dict[int, Slot],
    slots: list[Slot],
    rules: dict[str, EffectiveRules],
    proven_best: bool,
) -> ScheduleQuality:
    """The quality of a schedule. `slots` are every slot the season offered; they set the pace weeks."""
    dates_by_team: dict[tuple[str, str], list] = defaultdict(list)
    weeknights_by_team: Counter = Counter()
    weeknights_by_division_week: Counter = Counter()
    for game in games:
        slot = assignment[game.index]
        teams = [(game.division, game.home), (game.division, game.away)]
        for team in teams:
            dates_by_team[team].append(slot.start.date())
        if is_weeknight(slot):
            weeknights_by_team.update(teams)
            weeknights_by_division_week[(game.division, week_of(slot.start.date()))] += 1

    over_allowance = 0
    for (division, _week), count in weeknights_by_division_week.items():
        allowance = rules[division].weeknight_games_per_week
        if allowance is not None:
            over_allowance += max(0, count - allowance)

    weeks = pace_weeks(slots)
    doubleheaders = off_pace = 0
    for team_dates in dates_by_team.values():
        doubleheaders += sum(count - 1 for count in Counter(team_dates).values() if count > 1)
        team_weeks = [week_of(day) for day in team_dates]
        for checkpoint in range(1, len(weeks)):
            low, high = pace_band(len(team_dates), checkpoint, len(weeks))
            played = sum(1 for week in team_weeks if week <= weeks[checkpoint - 1])
            off_pace += max(0, low - played, played - high)

    return ScheduleQuality(
        doubleheaders=doubleheaders,
        weeknight_games=sum(weeknights_by_division_week.values()),
        most_weeknight_games_for_one_team=max(weeknights_by_team.values(), default=0),
        games_over_weeknight_allowance=over_allowance,
        off_pace_games=off_pace,
        proven_best=proven_best,
    )
