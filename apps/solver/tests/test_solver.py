from collections import Counter

from engine.config import League, load_league
from engine.schedule import schedule_league
from engine.slots import week_of
from engine.validate import validate_schedule
from tests.leagues import SAMPLE_LEAGUE, small_league, small_league_data


def test_a_small_league_gets_a_valid_schedule():
    league = small_league()
    outcome = schedule_league(league)

    assert outcome.ok, outcome.issues
    assert len(outcome.games) == 12
    assert set(outcome.assignment) == {g.index for g in outcome.games}
    assert validate_schedule(league, outcome.games, outcome.assignment) == []


def test_the_weekly_cap_is_respected():
    data = small_league_data()
    data["organization"]["rules"]["max_games_per_week"] = 2
    league = League.model_validate(data)
    outcome = schedule_league(league)

    assert outcome.ok, outcome.issues
    per_week = Counter()
    for game in outcome.games:
        week = week_of(outcome.assignment[game.index].start.date())
        per_week[(game.home, week)] += 1
        per_week[(game.away, week)] += 1
    assert max(per_week.values()) <= 2


def test_divisions_share_the_courts_without_a_team_in_two_places():
    data = small_league_data()
    data["season"]["divisions"].append({"name": "U12", "teams": ["Lions", "Tigers", "Bears", "Wolves"]})
    league = League.model_validate(data)
    outcome = schedule_league(league)

    assert outcome.ok, outcome.issues
    assert len(outcome.games) == 24
    assert len({slot.index for slot in outcome.assignment.values()}) == 24  # one game per court and time


def test_courts_with_their_own_hours_are_used_only_while_open():
    # Court 1 is open only 9:00-10:00; Court 2 is open 9:30-11:30, on a grid offset from Court 1's.
    # Six games over two weekends, but Court 1 has only four slots, so Court 2 must be used, with
    # its 9:30 games overlapping Court 1's 9:00 games.
    data = small_league_data()
    data["organization"]["rules"]["meetings_per_opponent"] = 1
    data["season"]["end_date"] = "2026-12-06"
    window = data["season"]["game_windows"][0]
    window.update({"end": "10:00", "courts": ["Court 1"]})
    data["season"]["game_windows"].append({**window, "start": "09:30", "end": "11:30", "courts": ["Court 2"]})
    league = League.model_validate(data)
    outcome = schedule_league(league)

    assert outcome.ok, outcome.issues
    assert validate_schedule(league, outcome.games, outcome.assignment) == []
    used = outcome.assignment.values()
    assert sum(slot.court == "Court 2" for slot in used) >= 2
    for slot in used:
        opens, closes = ("09:00", "10:00") if slot.court == "Court 1" else ("09:30", "11:30")
        assert opens <= f"{slot.start:%H:%M}" and f"{slot.end:%H:%M}" <= closes


def test_too_few_game_times_fail_the_precheck_with_a_reason():
    data = small_league_data()
    data["season"]["end_date"] = "2026-11-29"  # one weekend: 12 slots for 12 games
    data["season"]["game_windows"][0]["courts"] = ["Court 1"]  # now 6 slots
    outcome = schedule_league(League.model_validate(data))

    assert outcome.status == "precheck_failed"
    assert any("12 games need scheduling but the season has only 6 game slots" in i for i in outcome.issues)


def test_a_weekly_cap_too_low_for_the_season_fails_the_precheck():
    data = small_league_data()
    data["organization"]["rules"]["max_games_per_week"] = 1  # 6 games per team, 4 weeks
    outcome = schedule_league(League.model_validate(data))

    assert outcome.status == "precheck_failed"
    assert any("Division U10: each team plays 6 games, but at 1 per week" in i for i in outcome.issues)


def test_an_impossible_league_is_reported_as_infeasible():
    # Three teams each play twice, but every court is at the same single time.
    data = small_league_data()
    data["organization"]["gyms"][0]["courts"] = ["Court 1", "Court 2", "Court 3"]
    data["organization"]["rules"] = {"meetings_per_opponent": 1}
    data["season"].update({"start_date": "2026-11-28", "end_date": "2026-11-28"})
    data["season"]["game_windows"][0].update({"end": "10:00"})
    data["season"]["divisions"][0]["teams"] = ["Hawks", "Eagles", "Owls"]
    outcome = schedule_league(League.model_validate(data))

    assert outcome.status == "infeasible"
    assert outcome.issues and "No schedule can satisfy every rule" in outcome.issues[0]


def test_the_sample_league_is_scheduled_end_to_end():
    league = load_league(SAMPLE_LEAGUE)
    outcome = schedule_league(league, time_limit_seconds=120)

    assert outcome.ok, outcome.issues
    assert len(outcome.games) == 146  # 8 teams: 56 games, 10 teams: 90 games
    assert validate_schedule(league, outcome.games, outcome.assignment) == []
