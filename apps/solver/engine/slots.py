"""Turn weekly game windows into concrete slots: one court at one time on one date.

Blackouts are applied here: a slot they touch is never created, so the solver
only ever sees times that are free.

Times are local wall-clock times; the engine does not convert time zones yet.
"""

import dataclasses
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from engine.config import DAY_NAMES, Blackout, League


@dataclass(frozen=True)
class Slot:
    index: int
    gym: str
    court: str
    start: datetime
    end: datetime

    @property
    def court_key(self) -> tuple[str, str]:
        return (self.gym, self.court)


def week_of(day: date) -> tuple[int, int]:
    """The Monday-Sunday week a date falls in, as (ISO year, ISO week)."""
    year, week, _ = day.isocalendar()
    return (year, week)


def is_weeknight(slot: Slot) -> bool:
    """Whether a slot is on a weeknight (Monday to Friday), which the solver uses only when weekends run out."""
    return slot.start.weekday() < 5


def generate_slots(league: League) -> list[Slot]:
    """Every slot a game may use, in date and time order: the game windows' slots that no blackout touches."""
    return _numbered([slot for slot in window_slots(league) if blocking_blackout(league, slot) is None])


def window_slots(league: League) -> list[Slot]:
    """Every slot the game windows produce in the season, before blackouts, in date and time order.

    Each window is filled with back-to-back games from its start; a game that
    would run past the window's end is left out.
    """
    season = league.season
    slots: list[Slot] = []
    day = season.start_date
    while day <= season.end_date:
        for window in season.game_windows:
            if DAY_NAMES[day.weekday()] not in window.days:
                continue
            length = timedelta(minutes=window.game_length_minutes)
            window_end = datetime.combine(day, window.end)
            for gym, court in league.window_courts(window):
                start = datetime.combine(day, window.start)
                while start + length <= window_end:
                    slots.append(Slot(0, gym, court, start, start + length))
                    start += length
        day += timedelta(days=1)
    return _numbered(slots)


def blocking_blackout(league: League, slot: Slot) -> Blackout | None:
    """The first blackout that covers the slot's court at any moment of its time, or None.

    A slot that only touches a blackout's hours (ends as it starts) is not blocked.
    """
    day = slot.start.date()
    for blackout in league.season.blackouts:
        if not blackout.start_date <= day <= blackout.last_date:
            continue
        if blackout.gym is not None and blackout.gym != slot.gym:
            continue
        if blackout.courts is not None and slot.court not in blackout.courts:
            continue
        if blackout.start is None or blackout.end is None:
            return blackout
        if datetime.combine(day, blackout.start) < slot.end and slot.start < datetime.combine(day, blackout.end):
            return blackout
    return None


def _numbered(slots: list[Slot]) -> list[Slot]:
    ordered = sorted(slots, key=lambda s: (s.start, s.gym, s.court))
    return [dataclasses.replace(slot, index=i) for i, slot in enumerate(ordered)]
