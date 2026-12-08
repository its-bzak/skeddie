"""The quality report, measured on small hand-built schedules."""

from datetime import datetime, timedelta

from engine.config import EffectiveRules
from engine.matchups import Game
from engine.quality import ScheduleQuality, measure, pace_band, pace_weeks
from engine.slots import Slot

# Weekends of 2026: Sat 11-28, Sat 12-05, Sat 12-12, Sat 12-19. Tuesdays: 12-01, 12-08.


def slot(day: str, hour: int = 10) -> Slot:
    start = datetime.fromisoformat(f"{day}T{hour:02d}:00")
    return Slot(0, "Main Gym", "Court 1", start, start + timedelta(hours=1))


def quality(placed: list[tuple[str, str, Slot]], season_slots: list[Slot] | None = None,
            allowance: int | None = None) -> ScheduleQuality:
    """Measure games given as (home, away, slot). The season's slots default to the ones used."""
    games = [Game(i, "U10", home, away, 0) for i, (home, away, _) in enumerate(placed)]
    assignment = {i: s for i, (_, _, s) in enumerate(placed)}
    rules = {"U10": EffectiveRules(meetings_per_opponent=1, max_games_per_week=None,
                                   weeknight_games_per_week=allowance)}
    return measure(games, assignment, season_slots or list(assignment.values()), rules, proven_best=True)


def test_doubleheaders_count_each_extra_game_on_a_day():
    q = quality([
        ("A", "B", slot("2026-11-28", 9)),
        ("A", "C", slot("2026-11-28", 11)),
        ("A", "D", slot("2026-11-28", 13)),
        ("B", "C", slot("2026-11-29", 9)),
    ])
    assert q.doubleheaders == 2  # A plays three games on Saturday; B and C play on different days


def test_weeknight_games_and_the_most_for_one_team():
    q = quality([
        ("A", "B", slot("2026-12-01")),
        ("A", "C", slot("2026-12-03")),
        ("B", "C", slot("2026-12-05")),
    ])
    assert (q.weeknight_games, q.most_weeknight_games_for_one_team) == (2, 2)


def test_weeknight_games_over_the_allowance_are_counted_per_week():
    same_week = [("A", "B", slot("2026-12-01")), ("C", "D", slot("2026-12-03"))]
    other_weeks = [("A", "B", slot("2026-12-01")), ("C", "D", slot("2026-12-08"))]
    assert quality(same_week, allowance=1).games_over_weeknight_allowance == 1
    assert quality(same_week, allowance=0).games_over_weeknight_allowance == 2
    assert quality(other_weeks, allowance=1).games_over_weeknight_allowance == 0
    assert quality(same_week, allowance=None).games_over_weeknight_allowance == 0


def test_the_pace_band_rounds_down_and_up():
    assert pace_band(6, 1, 4) == (1, 2)
    assert pace_band(6, 2, 4) == (3, 3)
    assert pace_band(0, 3, 4) == (0, 0)


def test_pace_weeks_are_the_weeks_with_a_weekend_slot():
    slots = [slot("2026-11-28"), slot("2026-12-08"), slot("2026-12-19")]
    assert pace_weeks(slots) == [(2026, 48), (2026, 51)]
    assert pace_weeks([slot("2026-12-01"), slot("2026-12-08")]) == [(2026, 49), (2026, 50)]


def test_an_even_pace_scores_zero_and_bunching_is_counted():
    season = [slot("2026-11-28"), slot("2026-12-05"), slot("2026-12-12"), slot("2026-12-19")]
    opponents = ["B", "C", "D", "E"]
    even = [("A", team, season[week]) for week, team in enumerate(opponents)]
    bunched = [("A", team, slot("2026-11-28", 9 + i)) for i, team in enumerate(opponents)]

    assert quality(even, season).off_pace_games == 0
    # A plays all 4 games in week 1 of 4: 3, 2 and 1 games ahead at the three checkpoints.
    # B to E play their single game in week 1, which is within their band.
    assert quality(bunched, season).off_pace_games == 3 + 2 + 1


def test_a_week_with_only_weeknights_does_not_raise_the_pace_target():
    # Pace weeks: 11-28 and 12-19; the week of 12-08 only has a Tuesday.
    season = [slot("2026-11-28"), slot("2026-12-08"), slot("2026-12-19"), slot("2026-12-20")]
    games = [("A", "B", slot("2026-11-28")), ("A", "C", slot("2026-12-19")), ("A", "D", slot("2026-12-20"))]
    # Counting the Tuesday week, A would be one game behind after it.
    assert quality(games, season).off_pace_games == 0
