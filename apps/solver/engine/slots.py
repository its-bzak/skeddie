"""Turn weekly game windows into concrete slots: one court at one time on one date.

Times are local wall-clock times; the engine does not convert time zones yet.
"""

from dataclasses import dataclass
from datetime import date, datetime, timedelta

from engine.config import DAY_NAMES, League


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


def generate_slots(league: League) -> list[Slot]:
    """Every game slot in the season, in date and time order.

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

    slots.sort(key=lambda s: (s.start, s.gym, s.court))
    return [Slot(i, s.gym, s.court, s.start, s.end) for i, s in enumerate(slots)]
