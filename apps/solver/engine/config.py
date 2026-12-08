"""The league file: everything an organization decides about its season.

Every scheduling rule is a setting, never a constant in the engine. Rules are
layered: the organization sets defaults (`organization.rules`) and a division
may override any of them (`division.rules`). An override set to null removes
the organization's value for that division (for example, no weekly cap).

Unknown keys are rejected, so a setting the engine does not support yet fails
loudly instead of being silently ignored.
"""

import json
from datetime import date, time
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Day = Literal["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
DAY_NAMES: tuple[Day, ...] = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")  # index = date.weekday()


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class OrganizationRules(StrictModel):
    """Organization-wide defaults for every division."""

    meetings_per_opponent: int = Field(default=2, ge=1)
    # Most games a team may play in one Monday-Sunday week; None = no cap.
    max_games_per_week: int | None = Field(default=None, ge=1)
    # Soft: the most weeknight (Mon-Fri) games a division should have in one
    # week. More are used only when there is no other way. None = no allowance;
    # weeknight games are still kept to a minimum.
    weeknight_games_per_week: int | None = Field(default=None, ge=0)


class DivisionRules(StrictModel):
    """Per-division overrides. Only the keys present in the file take effect."""

    meetings_per_opponent: int | None = Field(default=None, ge=1)
    max_games_per_week: int | None = Field(default=None, ge=1)
    weeknight_games_per_week: int | None = Field(default=None, ge=0)

    @model_validator(mode="after")
    def meetings_cannot_be_removed(self) -> "DivisionRules":
        if "meetings_per_opponent" in self.model_fields_set and self.meetings_per_opponent is None:
            raise ValueError("meetings_per_opponent can be overridden but not set to null")
        return self


class EffectiveRules(StrictModel):
    """The rules that apply to one division after its overrides."""

    meetings_per_opponent: int
    max_games_per_week: int | None
    weeknight_games_per_week: int | None


class Gym(StrictModel):
    name: str = Field(min_length=1)
    courts: list[str] = Field(min_length=1)

    @model_validator(mode="after")
    def court_names_unique(self) -> "Gym":
        _require_unique(self.courts, f"court names in gym {self.name!r}")
        return self


class Organization(StrictModel):
    name: str = Field(min_length=1)
    rules: OrganizationRules = OrganizationRules()
    gyms: list[Gym] = Field(min_length=1)

    @model_validator(mode="after")
    def gym_names_unique(self) -> "Organization":
        _require_unique([gym.name for gym in self.gyms], "gym names")
        return self


class GameWindow(StrictModel):
    """Weekly game times at one gym: for example Sat and Sun, 9:00-17:00, 60-minute games."""

    days: list[Day] = Field(min_length=1)
    start: time
    end: time
    game_length_minutes: int = Field(ge=1)
    gym: str
    # Which of the gym's courts; omitted = all of them.
    courts: list[str] | None = None

    @model_validator(mode="after")
    def fits_at_least_one_game(self) -> "GameWindow":
        if self.end <= self.start:
            raise ValueError(f"end ({self.end:%H:%M}) must be after start ({self.start:%H:%M})")
        window_minutes = _minutes(self.end) - _minutes(self.start)
        if self.game_length_minutes > window_minutes:
            raise ValueError(
                f"a {self.game_length_minutes}-minute game does not fit in "
                f"{self.start:%H:%M}-{self.end:%H:%M}"
            )
        _require_unique(self.days, "days in a game window")
        return self


class Blackout(StrictModel):
    """Time when no game may be played: everywhere, at one gym, or on some of its courts.

    Covers start_date through end_date, inclusive. With start and end, only
    those hours are blocked, on every day of the range; without them, whole days.
    """

    name: str = Field(min_length=1)
    start_date: date
    # Omitted = start_date only.
    end_date: date | None = None
    # Both or neither; neither = the whole day.
    start: time | None = None
    end: time | None = None
    # Omitted = every gym.
    gym: str | None = None
    # Omitted = all of the gym's courts.
    courts: Annotated[list[str], Field(min_length=1)] | None = None

    @property
    def last_date(self) -> date:
        return self.end_date or self.start_date

    @model_validator(mode="after")
    def dates_hours_and_courts_make_sense(self) -> "Blackout":
        if self.last_date < self.start_date:
            raise ValueError(f"end_date ({self.end_date}) is before start_date ({self.start_date})")
        if (self.start is None) != (self.end is None):
            raise ValueError("give both start and end, or neither to block the whole day")
        if self.start is not None and self.end is not None and self.end <= self.start:
            raise ValueError(f"end ({self.end:%H:%M}) must be after start ({self.start:%H:%M})")
        if self.courts is not None:
            if self.gym is None:
                raise ValueError("courts needs a gym")
            _require_unique(self.courts, "courts in a blackout")
        return self


class Division(StrictModel):
    name: str = Field(min_length=1)
    teams: list[str] = Field(min_length=2)
    rules: DivisionRules = DivisionRules()

    @model_validator(mode="after")
    def team_names_unique(self) -> "Division":
        _require_unique(self.teams, f"team names in division {self.name!r}")
        return self


class Season(StrictModel):
    name: str = Field(min_length=1)
    start_date: date
    end_date: date
    game_windows: list[GameWindow] = Field(min_length=1)
    blackouts: list[Blackout] = []
    divisions: list[Division] = Field(min_length=1)

    @model_validator(mode="after")
    def dates_in_order(self) -> "Season":
        if self.end_date < self.start_date:
            raise ValueError(f"end_date ({self.end_date}) is before start_date ({self.start_date})")
        _require_unique([division.name for division in self.divisions], "division names")
        # A blackout wholly outside the season is almost always a wrong year.
        for number, blackout in enumerate(self.blackouts, start=1):
            if blackout.last_date < self.start_date or blackout.start_date > self.end_date:
                raise ValueError(
                    f"blackout {number} ({blackout.name!r}) is outside the season "
                    f"({self.start_date} to {self.end_date})"
                )
        return self


class League(StrictModel):
    organization: Organization
    season: Season

    @model_validator(mode="after")
    def windows_use_known_courts_without_overlap(self) -> "League":
        for number, window in enumerate(self.season.game_windows, start=1):
            self._require_known_courts(f"game window {number}", window.gym, window.courts)

        # Two windows on the same court, day and time would double-book the court.
        windows = list(enumerate(self.season.game_windows, start=1))
        for i, (number_a, a) in enumerate(windows):
            for number_b, b in windows[i + 1:]:
                shared_courts = set(self.window_courts(a)) & set(self.window_courts(b))
                shared_days = set(a.days) & set(b.days)
                if shared_courts and shared_days and a.start < b.end and b.start < a.end:
                    raise ValueError(f"game windows {number_a} and {number_b} overlap on the same court and day")
        return self

    @model_validator(mode="after")
    def blackouts_use_known_courts(self) -> "League":
        for number, blackout in enumerate(self.season.blackouts, start=1):
            if blackout.gym is not None:
                self._require_known_courts(f"blackout {number} ({blackout.name!r})", blackout.gym, blackout.courts)
        return self

    def _require_known_courts(self, what: str, gym: str, courts: list[str] | None) -> None:
        courts_by_gym = {g.name: g.courts for g in self.organization.gyms}
        if gym not in courts_by_gym:
            raise ValueError(f"{what} uses unknown gym {gym!r}")
        unknown = [c for c in courts or [] if c not in courts_by_gym[gym]]
        if unknown:
            raise ValueError(f"{what} uses unknown courts at {gym!r}: {', '.join(unknown)}")

    def window_courts(self, window: GameWindow) -> list[tuple[str, str]]:
        """(gym, court) pairs a game window covers."""
        gym = next(g for g in self.organization.gyms if g.name == window.gym)
        return [(gym.name, court) for court in (window.courts or gym.courts)]

    def effective_rules(self, division: Division) -> EffectiveRules:
        """The organization's rules with the division's overrides applied."""
        rules = self.organization.rules.model_dump()
        rules.update(division.rules.model_dump(include=division.rules.model_fields_set))
        return EffectiveRules(**rules)


def load_league(path: str | Path) -> League:
    """Read and validate a league file. Raises pydantic.ValidationError on invalid content."""
    # utf-8-sig also accepts the byte-order mark that Windows editors and PowerShell often add.
    with open(path, encoding="utf-8-sig") as file:
        return League.model_validate(json.load(file))


def _minutes(value: time) -> int:
    return value.hour * 60 + value.minute


def _require_unique(values: list, what: str) -> None:
    duplicates = sorted({v for v in values if values.count(v) > 1})
    if duplicates:
        raise ValueError(f"duplicate {what}: {', '.join(map(str, duplicates))}")
