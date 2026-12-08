from datetime import date, datetime

from engine.config import League
from engine.slots import Slot, blocking_blackout, generate_slots, is_weeknight, week_of, window_slots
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


def with_blackouts(*blackouts: dict, data: dict | None = None) -> League:
    data = data or small_league_data()
    data["season"]["blackouts"] = [{"name": f"Blackout {i}", **b} for i, b in enumerate(blackouts, start=1)]
    return League.model_validate(data)


def starts_on(slots, day: date) -> list[tuple[str, int]]:
    return sorted((s.court, s.start.hour) for s in slots if s.start.date() == day)


def test_a_league_wide_blackout_removes_every_slot_that_day():
    slots = generate_slots(with_blackouts({"start_date": "2026-11-28"}))
    assert len(slots) == 48 - 6
    assert starts_on(slots, date(2026, 11, 28)) == []
    assert len(starts_on(slots, date(2026, 11, 29))) == 6


def test_a_blackout_range_includes_both_end_dates():
    slots = generate_slots(with_blackouts({"start_date": "2026-12-05", "end_date": "2026-12-13"}))
    assert len(slots) == 48 - 24
    assert {s.start.date() for s in slots} == {date(2026, 11, 28), date(2026, 11, 29), date(2026, 12, 19),
                                               date(2026, 12, 20)}


def test_a_gym_blackout_spares_other_gyms():
    data = small_league_data()
    data["organization"]["gyms"].append({"name": "Annex", "courts": ["Court A"]})
    data["season"]["game_windows"].append(
        {"days": ["Sat"], "start": "09:00", "end": "12:00", "game_length_minutes": 60, "gym": "Annex"}
    )
    slots = generate_slots(with_blackouts({"start_date": "2026-11-28", "gym": "Main Gym"}, data=data))
    assert {(s.gym, s.court) for s in slots if s.start.date() == date(2026, 11, 28)} == {("Annex", "Court A")}


def test_a_court_blackout_spares_the_other_court():
    slots = generate_slots(with_blackouts({"start_date": "2026-11-28", "gym": "Main Gym", "courts": ["Court 2"]}))
    assert starts_on(slots, date(2026, 11, 28)) == [("Court 1", 9), ("Court 1", 10), ("Court 1", 11)]


def test_a_part_day_blackout_removes_only_the_slots_it_overlaps():
    slots = generate_slots(with_blackouts({"start_date": "2026-11-28", "start": "10:30", "end": "10:45"}))
    assert starts_on(slots, date(2026, 11, 28)) == [("Court 1", 9), ("Court 1", 11), ("Court 2", 9), ("Court 2", 11)]


def test_a_blackout_that_only_touches_a_slot_removes_nothing():
    league = with_blackouts(
        {"start_date": "2026-11-28", "start": "08:00", "end": "09:00"},
        {"start_date": "2026-11-28", "start": "12:00", "end": "13:00"},
    )
    assert len(generate_slots(league)) == 48


def test_blackout_hours_apply_on_every_day_of_the_range():
    slots = generate_slots(with_blackouts({"start_date": "2026-11-28", "end_date": "2026-12-06", "start": "09:00",
                                           "end": "10:00"}))
    assert len(slots) == 48 - 4 * 2  # four game days in the range, two courts each
    nine_oclock_days = {s.start.date() for s in slots if s.start.hour == 9}
    assert nine_oclock_days == {date(2026, 12, 12), date(2026, 12, 13), date(2026, 12, 19), date(2026, 12, 20)}


def test_slots_are_renumbered_after_blackouts():
    slots = generate_slots(with_blackouts({"start_date": "2026-11-28"}))
    assert [s.index for s in slots] == list(range(len(slots)))
    assert slots == sorted(slots, key=lambda s: (s.start, s.gym, s.court))


def test_window_slots_ignore_blackouts():
    league = with_blackouts({"start_date": "2026-11-28"})
    assert len(window_slots(league)) == 48
    blocked = [s for s in window_slots(league) if blocking_blackout(league, s)]
    assert len(blocked) == 6 and {blocking_blackout(league, s).name for s in blocked} == {"Blackout 1"}


def test_weeknights_are_monday_to_friday():
    def on(day: str) -> Slot:
        start = datetime.fromisoformat(f"{day}T18:00")
        return Slot(0, "Main Gym", "Court 1", start, start)

    # 2026-11-23 is a Monday.
    assert [is_weeknight(on(f"2026-11-{d}")) for d in range(23, 30)] == [True] * 5 + [False] * 2
