"""The validator must catch every kind of broken schedule, independently of the solver."""

import dataclasses
import re
from datetime import timedelta

import pytest

from engine.config import League
from engine.schedule import schedule_league
from engine.validate import validate_schedule
from tests.leagues import small_league_data


@pytest.fixture(scope="module")
def solved():
    data = small_league_data()
    data["organization"]["rules"]["max_games_per_week"] = 2
    league = League.model_validate(data)
    outcome = schedule_league(league)
    assert outcome.ok, outcome.issues
    return league, outcome


def check(league, games, assignment):
    return validate_schedule(league, games, assignment)


def test_a_solved_schedule_is_valid(solved):
    league, outcome = solved
    assert check(league, outcome.games, outcome.assignment) == []


def test_a_game_without_a_time_is_caught(solved):
    league, outcome = solved
    assignment = dict(outcome.assignment)
    del assignment[0]
    assert any("has no time" in v for v in check(league, outcome.games, assignment))


def test_two_games_on_one_court_at_once_are_caught(solved):
    league, outcome = solved
    assignment = dict(outcome.assignment)
    first, other = outcome.games[0], next(
        g for g in outcome.games if {g.home, g.away}.isdisjoint({outcome.games[0].home, outcome.games[0].away})
    )
    assignment[other.index] = assignment[first.index]
    assert any("holds two games at once" in v for v in check(league, outcome.games, assignment))


def test_a_team_in_two_places_at_once_is_caught(solved):
    league, outcome = solved
    assignment = dict(outcome.assignment)
    first = outcome.games[0]
    other = next(g for g in outcome.games[1:] if first.home in (g.home, g.away))
    slot = assignment[first.index]
    other_court = "Court 2" if slot.court == "Court 1" else "Court 1"
    assignment[other.index] = dataclasses.replace(slot, index=-1, court=other_court)
    assert any(f"{first.home} (U10) is in two games at once" in v for v in check(league, outcome.games, assignment))


def test_a_broken_weekly_cap_is_caught(solved):
    league, outcome = solved
    team = outcome.games[0].home
    team_games = [g for g in outcome.games if team in (g.home, g.away)][:3]
    base = outcome.assignment[team_games[0].index]
    assignment = dict(outcome.assignment)
    # Same Saturday, three different hours: no overlap, but three games in one week.
    for hour, game in enumerate(team_games):
        start = base.start.replace(hour=9 + hour)
        assignment[game.index] = dataclasses.replace(base, index=-1 - hour, start=start, end=start + timedelta(hours=1))
    violations = check(league, outcome.games, assignment)
    # At least 3: the team may already have had another game that week.
    assert any(re.search(rf"{team} \(U10\) plays [3-9] games in week .* the cap is 2", v) for v in violations)


def test_a_game_outside_the_season_is_caught(solved):
    league, outcome = solved
    assignment = dict(outcome.assignment)
    slot = assignment[0]
    year = timedelta(days=365)
    assignment[0] = dataclasses.replace(slot, start=slot.start + year, end=slot.end + year)
    assert any("outside the season" in v for v in check(league, outcome.games, assignment))


def test_a_missing_meeting_is_caught(solved):
    league, outcome = solved
    games = outcome.games[1:]
    first = outcome.games[0]
    assert any(
        "meet 1 times instead of 2" in v and first.home in v and first.away in v
        for v in check(league, games, {g.index: outcome.assignment[g.index] for g in games})
    )


def test_an_uneven_home_split_is_caught(solved):
    league, outcome = solved
    first = outcome.games[0]
    rematch = next(g for g in outcome.games[1:] if {g.home, g.away} == {first.home, first.away})
    flipped = dataclasses.replace(rematch, home=rematch.away, away=rematch.home)
    games = [flipped if g.index == rematch.index else g for g in outcome.games]
    assert any("hosts" in v for v in check(league, games, outcome.assignment))


def with_blackout(**blackout) -> League:
    """The small league plus one blackout, to check a schedule that was solved without it."""
    data = small_league_data()
    data["season"]["blackouts"] = [{"name": "Gym closed", **blackout}]
    return League.model_validate(data)


def in_blackout(game, slot) -> str:
    return (f"{game.home} vs {game.away} (U10) on {slot.start:%Y-%m-%d %H:%M} at Main Gym {slot.court} "
            "falls in the blackout 'Gym closed'")


def test_a_game_in_a_whole_day_blackout_is_caught(solved):
    _, outcome = solved
    game = outcome.games[0]
    slot = outcome.assignment[game.index]
    league = with_blackout(start_date=f"{slot.start:%Y-%m-%d}")
    assert in_blackout(game, slot) in check(league, outcome.games, outcome.assignment)


def test_a_game_overlapping_part_day_blackout_hours_is_caught(solved):
    _, outcome = solved
    game = outcome.games[0]
    slot = outcome.assignment[game.index]
    half = timedelta(minutes=30)
    league = with_blackout(start_date=f"{slot.start:%Y-%m-%d}", start=f"{slot.start + half:%H:%M}",
                           end=f"{slot.end + half:%H:%M}", gym="Main Gym", courts=[slot.court])
    assert in_blackout(game, slot) in check(league, outcome.games, outcome.assignment)


def test_a_game_that_only_touches_blackout_hours_is_not_flagged(solved):
    _, outcome = solved
    game = outcome.games[0]
    slot = outcome.assignment[game.index]
    league = with_blackout(start_date=f"{slot.start:%Y-%m-%d}", start="08:00", end=f"{slot.start:%H:%M}")
    assert in_blackout(game, slot) not in check(league, outcome.games, outcome.assignment)


def test_a_blackout_on_another_court_is_not_flagged(solved):
    _, outcome = solved
    slot = outcome.assignment[outcome.games[0].index]
    other_court = "Court 2" if slot.court == "Court 1" else "Court 1"
    league = with_blackout(start_date=f"{slot.start:%Y-%m-%d}", gym="Main Gym", courts=[other_court])
    violations = check(league, outcome.games, outcome.assignment)
    assert not any(f"at Main Gym {slot.court} falls in" in v for v in violations)


def test_a_blackout_range_covers_its_last_day(solved):
    _, outcome = solved
    game = outcome.games[0]
    slot = outcome.assignment[game.index]
    day_before = slot.start - timedelta(days=1)
    league = with_blackout(start_date=f"{day_before:%Y-%m-%d}", end_date=f"{slot.start:%Y-%m-%d}")
    assert in_blackout(game, slot) in check(league, outcome.games, outcome.assignment)


def move_first_game(outcome, **changes):
    """Move game 0 to a changed copy of its slot; returns the game, its new slot and the new assignment."""
    game = outcome.games[0]
    slot = dataclasses.replace(outcome.assignment[game.index], index=-1, **changes)
    return game, slot, {**outcome.assignment, game.index: slot}


def outside_windows(game, slot) -> str:
    return (f"{game.home} vs {game.away} (U10) on {slot.start:%a %Y-%m-%d %H:%M}-{slot.end:%H:%M} at "
            f"Main Gym {slot.court} is not inside any game window")


def test_a_game_after_the_window_closes_is_caught(solved):
    league, outcome = solved
    start = outcome.assignment[outcome.games[0].index].start.replace(hour=12)
    game, slot, assignment = move_first_game(outcome, start=start, end=start + timedelta(hours=1))
    assert outside_windows(game, slot) in check(league, outcome.games, assignment)


def test_a_game_on_a_day_without_a_window_is_caught(solved):
    league, outcome = solved
    start = outcome.assignment[outcome.games[0].index].start
    monday = start + timedelta(days=7 - start.weekday())
    game, slot, assignment = move_first_game(outcome, start=monday, end=monday + timedelta(hours=1))
    assert outside_windows(game, slot) in check(league, outcome.games, assignment)


def test_a_game_of_the_wrong_length_is_caught(solved):
    league, outcome = solved
    start = outcome.assignment[outcome.games[0].index].start
    game, slot, assignment = move_first_game(outcome, end=start + timedelta(minutes=30))
    assert outside_windows(game, slot) in check(league, outcome.games, assignment)


def test_a_game_on_a_court_its_window_does_not_use_is_caught(solved):
    _, outcome = solved
    data = small_league_data()
    data["season"]["game_windows"][0]["courts"] = ["Court 1"]
    game, slot, assignment = move_first_game(outcome, court="Court 2")
    assert outside_windows(game, slot) in check(League.model_validate(data), outcome.games, assignment)
