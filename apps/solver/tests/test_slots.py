from datetime import date, datetime

from engine.config import League
from engine.slots import generate_slots, week_of
from tests.leagues import small_league, small_league_data


def test_slots_cover_each_window_day_court_and_game_time_in_the_season():
    slots = generate_slots(small_league())

    # 4 weekends x 2 days x 2 courts x 3 one-hour games (9-12).
    assert len(slots) == 48
    assert {s.start.strftime("%a") for s in slots} == {"Sat", "Sun"}
    assert min(s.start for s in slots) == datetime(2026, 11, 28, 9)
    assert max(s.end for s in slots) == datetime(2026, 12, 20, 12)
    assert {s.court for s in slots} == {"Court 1", "Court 2"}
    assert [s.index for s in slots] == list(range(48))
    assert slots == sorted(slots, key=lambda s: (s.start, s.gym, s.court))


def test_a_game_that_would_run_past_the_window_is_left_out():
    data = small_league_data()
    data["season"]["game_windows"][0].update({"end": "11:30", "game_length_minutes": 60})
    slots = generate_slots(League.model_validate(data))
    assert {s.start.hour for s in slots} == {9, 10}
    assert all(s.end.hour <= 11 for s in slots)


def test_a_window_can_use_some_of_a_gyms_courts():
    data = small_league_data()
    data["season"]["game_windows"][0]["courts"] = ["Court 2"]
    slots = generate_slots(League.model_validate(data))
    assert {s.court for s in slots} == {"Court 2"}
    assert len(slots) == 24


def test_season_dates_are_inclusive():
    data = small_league_data()
    data["season"].update({"start_date": "2026-11-29", "end_date": "2026-11-29"})
    slots = generate_slots(League.model_validate(data))
    assert {s.start.date() for s in slots} == {date(2026, 11, 29)}


def test_weeks_run_monday_to_sunday():
    assert week_of(date(2026, 11, 23)) == week_of(date(2026, 11, 29))  # Monday and Sunday
    assert week_of(date(2026, 11, 29)) != week_of(date(2026, 11, 30))  # Sunday and the next Monday
