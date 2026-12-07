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
from typing import Literal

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


class DivisionRules(StrictModel):
    """Per-division overrides. Only the keys present in the file take effect."""

    meetings_per_opponent: int | None = Field(default=None, ge=1)
    max_games_per_week: int | None = Field(default=None, ge=1)

    @model_validator(mode="after")
    def meetings_cannot_be_removed(self) -> "DivisionRules":
        if "meetings_per_opponent" in self.model_fields_set and self.meetings_per_opponent is None:
            raise ValueError("meetings_per_opponent can be overridden but not set to null")
        return self


class EffectiveRules(StrictModel):
    """The rules that apply to one division after its overrides."""

    meetings_per_opponent: int
    max_games_per_week: int | None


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
    divisions: list[Division] = Field(min_length=1)

    @model_validator(mode="after")
    def dates_in_order(self) -> "Season":
        if self.end_date < self.start_date:
            raise ValueError(f"end_date ({self.end_date}) is before start_date ({self.start_date})")
        _require_unique([division.name for division in self.divisions], "division names")
        return self


class League(StrictModel):
    organization: Organization
    season: Season

    @model_validator(mode="after")
    def windows_use_known_courts_without_overlap(self) -> "League":
        courts_by_gym = {gym.name: gym.courts for gym in self.organization.gyms}
        for number, window in enumerate(self.season.game_windows, start=1):
            if window.gym not in courts_by_gym:
                raise ValueError(f"game window {number} uses unknown gym {window.gym!r}")
            unknown = [c for c in window.courts or [] if c not in courts_by_gym[window.gym]]
            if unknown:
                raise ValueError(f"game window {number} uses unknown courts at {window.gym!r}: {', '.join(unknown)}")

        # Two windows on the same court, day and time would double-book the court.
        windows = list(enumerate(self.season.game_windows, start=1))
        for i, (number_a, a) in enumerate(windows):
            for number_b, b in windows[i + 1:]:
                shared_courts = set(self.window_courts(a)) & set(self.window_courts(b))
                shared_days = set(a.days) & set(b.days)
                if shared_courts and shared_days and a.start < b.end and b.start < a.end:
                    raise ValueError(f"game windows {number_a} and {number_b} overlap on the same court and day")
        return self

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
