import json
from datetime import date, time

import pytest
from pydantic import ValidationError

from engine.config import League, load_league
from tests.leagues import SAMPLE_LEAGUE, small_league_data


def validate(data: dict) -> League:
    return League.model_validate(data)


def test_the_sample_league_loads():
    league = load_league(SAMPLE_LEAGUE)
    assert [d.name for d in league.season.divisions] == ["U10", "U12"]
    rules = league.effective_rules(league.season.divisions[0])
    assert (rules.meetings_per_opponent, rules.max_games_per_week) == (2, 2)


def test_a_file_saved_with_a_byte_order_mark_loads(tmp_path):
    path = tmp_path / "league.json"
    path.write_text(json.dumps(small_league_data()), encoding="utf-8-sig")
    assert load_league(path).season.name == "Test Season"


def test_organization_defaults_apply_when_a_division_sets_nothing():
    data = small_league_data()
    del data["organization"]["rules"]
    league = validate(data)
    rules = league.effective_rules(league.season.divisions[0])
    assert (rules.meetings_per_opponent, rules.max_games_per_week) == (2, None)


def test_a_division_override_wins_over_the_organization():
    data = small_league_data()
    data["season"]["divisions"][0]["rules"] = {"meetings_per_opponent": 3, "max_games_per_week": 1}
    league = validate(data)
    rules = league.effective_rules(league.season.divisions[0])
    assert (rules.meetings_per_opponent, rules.max_games_per_week) == (3, 1)


def test_a_division_can_remove_the_weekly_cap_but_keeps_other_defaults():
    data = small_league_data()
    data["season"]["divisions"][0]["rules"] = {"max_games_per_week": None}
    league = validate(data)
    rules = league.effective_rules(league.season.divisions[0])
    assert (rules.meetings_per_opponent, rules.max_games_per_week) == (2, None)


def test_the_weeknight_allowance_defaults_to_none_and_divisions_can_override_or_remove_it():
    data = small_league_data()
    data["organization"]["rules"]["weeknight_games_per_week"] = 1
    for name, allowance in [("U12", 0), ("U14", None)]:
        data["season"]["divisions"].append(
            {"name": name, "teams": ["A", "B"], "rules": {"weeknight_games_per_week": allowance}}
        )
    league = validate(data)
    allowances = [league.effective_rules(d).weeknight_games_per_week for d in league.season.divisions]
    assert allowances == [1, 0, None]
    assert validate(small_league_data()).effective_rules(league.season.divisions[0]).weeknight_games_per_week is None


def test_the_weeknight_allowance_cannot_be_negative():
    data = small_league_data()
    data["organization"]["rules"]["weeknight_games_per_week"] = -1
    with pytest.raises(ValidationError, match="greater than or equal to 0"):
        validate(data)


def test_meetings_per_opponent_cannot_be_removed():
    data = small_league_data()
    data["season"]["divisions"][0]["rules"] = {"meetings_per_opponent": None}
    with pytest.raises(ValidationError, match="can be overridden but not set to null"):
        validate(data)


@pytest.mark.parametrize(
    "section, key",
    [("season", "coaches"), ("organization", "timezone"), (None, "notes")],
)
def test_unsupported_settings_are_rejected_not_ignored(section, key):
    data = small_league_data()
    (data[section] if section else data)[key] = "anything"
    with pytest.raises(ValidationError, match="Extra inputs are not permitted"):
        validate(data)


def test_unknown_rule_is_rejected():
    data = small_league_data()
    data["organization"]["rules"]["max_games_per_day"] = 2
    with pytest.raises(ValidationError, match="Extra inputs are not permitted"):
        validate(data)


def test_season_must_end_after_it_starts():
    data = small_league_data()
    data["season"]["end_date"] = "2026-11-01"
    with pytest.raises(ValidationError, match="is before start_date"):
        validate(data)


@pytest.mark.parametrize(
    "change, message",
    [
        ({"end": "08:00"}, "must be after start"),
        ({"end": "09:30"}, "does not fit"),
        ({"gym": "Annex"}, "unknown gym 'Annex'"),
        ({"courts": ["Court 9"]}, "unknown courts at 'Main Gym': Court 9"),
        ({"days": ["Sat", "Sat"]}, "duplicate days"),
        ({"days": ["Funday"]}, "Input should be"),
    ],
)
def test_bad_game_windows_are_rejected(change, message):
    data = small_league_data()
    data["season"]["game_windows"][0].update(change)
    with pytest.raises(ValidationError, match=message):
        validate(data)


def test_overlapping_windows_on_the_same_court_are_rejected():
    data = small_league_data()
    data["season"]["game_windows"].append(
        {"days": ["Sun"], "start": "11:00", "end": "13:00", "game_length_minutes": 60, "gym": "Main Gym",
         "courts": ["Court 2"]}
    )
    with pytest.raises(ValidationError, match="windows 1 and 2 overlap"):
        validate(data)


def test_windows_may_share_a_time_on_different_courts():
    data = small_league_data()
    data["season"]["game_windows"][0]["courts"] = ["Court 1"]
    data["season"]["game_windows"].append(
        {"days": ["Sat"], "start": "09:00", "end": "12:00", "game_length_minutes": 90, "gym": "Main Gym",
         "courts": ["Court 2"]}
    )
    validate(data)


@pytest.mark.parametrize(
    "teams, message",
    [(["Hawks"], "at least 2 items"), (["Hawks", "Owls", "Hawks"], "duplicate team names")],
)
def test_division_teams_are_checked(teams, message):
    data = small_league_data()
    data["season"]["divisions"][0]["teams"] = teams
    with pytest.raises(ValidationError, match=message):
        validate(data)


def test_names_must_be_unique():
    data = small_league_data()
    data["season"]["divisions"].append({"name": "U10", "teams": ["A", "B"]})
    with pytest.raises(ValidationError, match="duplicate division names: U10"):
        validate(data)


def test_blackouts_are_optional():
    assert validate(small_league_data()).season.blackouts == []


def test_blackouts_of_every_kind_load():
    data = small_league_data()
    data["season"]["blackouts"] = [
        {"name": "Holiday", "start_date": "2026-12-05"},
        {"name": "Break", "start_date": "2026-12-12", "end_date": "2026-12-13"},
        {"name": "Concert", "start_date": "2026-12-19", "start": "10:00", "end": "11:00", "gym": "Main Gym"},
        {"name": "Meet", "start_date": "2026-12-20", "gym": "Main Gym", "courts": ["Court 2"]},
    ]
    holiday, school_break, concert, meet = validate(data).season.blackouts

    assert (holiday.start_date, holiday.last_date, holiday.start, holiday.gym) == (
        date(2026, 12, 5), date(2026, 12, 5), None, None
    )
    assert school_break.last_date == date(2026, 12, 13)
    assert (concert.start, concert.end, concert.courts) == (time(10), time(11), None)
    assert meet.courts == ["Court 2"]


def test_a_blackout_may_run_past_the_season():
    data = small_league_data()
    data["season"]["blackouts"] = [{"name": "Break", "start_date": "2026-11-20", "end_date": "2026-11-28"}]
    validate(data)


@pytest.mark.parametrize(
    "change, message",
    [
        ({"end_date": "2026-12-04"}, r"end_date \(2026-12-04\) is before start_date"),
        ({"start": "10:00"}, "give both start and end"),
        ({"end": "10:00"}, "give both start and end"),
        ({"start": "11:00", "end": "10:00"}, "must be after start"),
        ({"courts": ["Court 1"]}, "courts needs a gym"),
        ({"gym": "Main Gym", "courts": ["Court 1", "Court 1"]}, "duplicate courts in a blackout: Court 1"),
        ({"gym": "Main Gym", "courts": []}, "at least 1 item"),
        ({"gym": "Annex"}, r"blackout 1 \('Holiday'\) uses unknown gym 'Annex'"),
        ({"gym": "Main Gym", "courts": ["Court 9"]}, "unknown courts at 'Main Gym': Court 9"),
        ({"start_date": "2025-12-05"}, r"blackout 1 \('Holiday'\) is outside the season"),
        ({"name": ""}, "at least 1 character"),
        ({"reason": "snow"}, "Extra inputs are not permitted"),
    ],
)
def test_bad_blackouts_are_rejected(change, message):
    data = small_league_data()
    data["season"]["blackouts"] = [{"name": "Holiday", "start_date": "2026-12-05", **change}]
    with pytest.raises(ValidationError, match=message):
        validate(data)
