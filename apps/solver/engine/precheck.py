"""Capacity checks before solving, so obvious problems get a plain explanation.

These are necessary conditions only: passing them does not guarantee the
solver finds a schedule, but failing them proves it cannot.
"""

from collections import Counter

from engine.config import League
from engine.matchups import Game
from engine.slots import Slot, week_of


def precheck(league: League, games: list[Game], slots: list[Slot]) -> list[str]:
    """Reasons the season cannot be scheduled; empty when nothing obvious is wrong."""
    season = league.season
    if not slots:
        return [
            f"The game windows produce no game times between {season.start_date} and {season.end_date}. "
            "Check the windows' days and the season dates."
        ]

    problems = []
    if len(games) > len(slots):
        problems.append(
            f"{len(games)} games need scheduling but the season has only {len(slots)} game slots. "
            "Add game times or courts, or lengthen the season."
        )

    weeks_with_slots = len({week_of(slot.start.date()) for slot in slots})
    games_per_team = Counter()
    for game in games:
        games_per_team[(game.division, game.home)] += 1
        games_per_team[(game.division, game.away)] += 1

    for division in season.divisions:
        cap = league.effective_rules(division).max_games_per_week
        if cap is None:
            continue
        most = max(games_per_team[(division.name, team)] for team in division.teams)
        if most > cap * weeks_with_slots:
            problems.append(
                f"Division {division.name}: each team plays {most} games, but at {cap} per week the "
                f"{weeks_with_slots} weeks with game times allow only {cap * weeks_with_slots}. "
                "Raise max_games_per_week, add game times, or lengthen the season."
            )
    return problems
