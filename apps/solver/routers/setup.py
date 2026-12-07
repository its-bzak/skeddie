"""Setup API: the scheduler options an admin sets before building a schedule.

Covers each division's rules, the weekly game-time windows (slot rules) and
the organization's days off. Seasons, teams and fields are read here but are
still created with seed.py or pgAdmin (docs/MVP.md, Milestone 2).

Changing game times or days off takes effect the next time slots are
generated, which the frontend does at the start of every build.

Every route requires a signed-in admin of the organization in the URL and
runs under row-level security (see auth.py).
"""

import uuid
from collections import defaultdict
from datetime import date, datetime, time
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, Field as PydanticField, model_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from auth import org_admin_db
from database import get_db
from models import Division, Field, Season, SlotRule, Sport, Team, TimeSlot, Unavailability, Venue
from routers.common import season_in_org
from services.problem import planned_games_per_team
from services.runs import default_time_limit_seconds, planned_game_count
from services.slot_carver import RuleSpec, find_overlapping_rules

router = APIRouter(prefix="/orgs/{org_id}", tags=["setup"], dependencies=[Depends(org_admin_db)])

DAY_NAMES = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
MAX_REPORTED_CLASHES = 10

DayOfWeek = Annotated[int, PydanticField(ge=0, le=6)]  # 0 = Monday


# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------


class SeasonOut(BaseModel):
    id: uuid.UUID
    name: str
    sport: str
    start_date: date
    end_date: date
    makeup_weeks: int


class TeamOut(BaseModel):
    id: uuid.UUID
    name: str


class DivisionOut(BaseModel):
    id: uuid.UUID
    name: str
    teams: list[TeamOut]
    meetings_per_opponent: int | None
    games_per_team: int | None
    max_games_per_week: int | None
    allow_back_to_back_days: bool
    planned_games_per_team: int | None


class FieldOut(BaseModel):
    id: uuid.UUID
    name: str
    venue_name: str | None


class SlotRuleOut(BaseModel):
    id: uuid.UUID
    field_id: uuid.UUID
    division_id: uuid.UUID | None
    day_of_week: int
    start_time: time
    end_time: time
    game_length_minutes: int
    is_fallback: bool


class DayOffOut(BaseModel):
    id: uuid.UUID
    start_date: date
    end_date: date | None  # None = a single day
    reason: str | None


class SlotOut(BaseModel):
    id: uuid.UUID
    field_id: uuid.UUID
    field_name: str
    start_time: datetime
    end_time: datetime
    is_fallback: bool
    division_id: uuid.UUID | None
    event_id: uuid.UUID | None


class SetupOut(BaseModel):
    season: SeasonOut
    divisions: list[DivisionOut]
    fields: list[FieldOut]  # the fields of the season's sport
    slot_rules: list[SlotRuleOut]
    days_off: list[DayOffOut]  # whole-day organization blackouts that touch the season
    planned_games: int
    slots: int  # generated so far
    fallback_slots: int
    default_time_limit_seconds: int


class DivisionRulesIn(BaseModel):
    """A division's complete scheduling rules; every field is replaced."""

    meetings_per_opponent: int | None = PydanticField(default=None, ge=1, le=10)
    games_per_team: int | None = PydanticField(default=None, ge=1, le=200)
    max_games_per_week: int | None = PydanticField(default=None, ge=1, le=7)
    allow_back_to_back_days: bool = False

    @model_validator(mode="after")
    def one_game_count(self) -> "DivisionRulesIn":
        if (self.meetings_per_opponent is None) == (self.games_per_team is None):
            raise ValueError("Set either how many times teams meet each opponent or how many games each team plays")
        return self


class GameTimesIn(BaseModel):
    """One weekly window on several fields and days; creates one slot rule per field and day."""

    field_ids: list[uuid.UUID] = PydanticField(min_length=1)
    days_of_week: list[DayOfWeek] = PydanticField(min_length=1)
    start_time: time
    end_time: time
    game_length_minutes: int = PydanticField(ge=15, le=480)
    is_fallback: bool = False
    division_id: uuid.UUID | None = None  # None = open to every division

    @model_validator(mode="after")
    def window_fits_a_game(self) -> "GameTimesIn":
        if self.end_time <= self.start_time:
            raise ValueError("The window must end after it starts")
        window_minutes = _minutes(self.end_time) - _minutes(self.start_time)
        if self.game_length_minutes > window_minutes:
            raise ValueError("The window is shorter than one game")
        return self


class DayOffIn(BaseModel):
    start_date: date
    end_date: date | None = None  # last day off, inclusive; None = a single day
    reason: str | None = PydanticField(default=None, max_length=255)

    @model_validator(mode="after")
    def dates_in_order(self) -> "DayOffIn":
        if self.end_date is not None and self.end_date < self.start_date:
            raise ValueError("The last day off can't be before the first")
        return self


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _minutes(clock: time) -> int:
    return clock.hour * 60 + clock.minute


def _division_out(division: Division, teams: list[TeamOut]) -> DivisionOut:
    return DivisionOut(
        id=division.id,
        name=division.name,
        teams=teams,
        meetings_per_opponent=division.meetings_per_opponent,
        games_per_team=division.games_per_team,
        max_games_per_week=division.max_games_per_week,
        allow_back_to_back_days=division.allow_back_to_back_days,
        planned_games_per_team=planned_games_per_team(
            division.games_per_team, division.meetings_per_opponent, len(teams)
        ),
    )


def _teams_of(db: Session, division_id: uuid.UUID) -> list[TeamOut]:
    teams = db.scalars(select(Team).where(Team.division_id == division_id).order_by(Team.name))
    return [TeamOut(id=t.id, name=t.name) for t in teams]


def _rule_out(rule: SlotRule) -> SlotRuleOut:
    return SlotRuleOut(
        id=rule.id,
        field_id=rule.field_id,
        division_id=rule.division_id,
        day_of_week=rule.day_of_week,
        start_time=rule.start_time,
        end_time=rule.end_time,
        game_length_minutes=rule.slot_duration_mins,
        is_fallback=rule.is_fallback,
    )


def _day_off_out(row: Unavailability) -> DayOffOut:
    return DayOffOut(id=row.id, start_date=row.specific_date, end_date=row.end_date, reason=row.reason)


def _spec(rule: SlotRule) -> RuleSpec:
    return RuleSpec(rule.id, rule.field_id, rule.division_id, rule.day_of_week, rule.start_time, rule.end_time,
                    rule.slot_duration_mins)


def _unprocessable(detail: str) -> HTTPException:
    return HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail)


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------


@router.get("/seasons", response_model=list[SeasonOut])
def list_seasons(org_id: uuid.UUID, db: Session = Depends(get_db)):
    rows = db.execute(
        select(Season, Sport.name)
        .join(Sport, Sport.id == Season.sport_id)
        .where(Season.organization_id == org_id)
        .order_by(Season.start_date.desc(), Season.name)
    ).all()
    return [
        SeasonOut(id=s.id, name=s.name, sport=sport, start_date=s.start_date, end_date=s.end_date,
                  makeup_weeks=s.makeup_weeks)
        for s, sport in rows
    ]


@router.get("/seasons/{season_id}/setup", response_model=SetupOut)
def get_setup(org_id: uuid.UUID, season_id: uuid.UUID, db: Session = Depends(get_db)):
    """Everything the setup screen shows, in one read."""
    season = season_in_org(db, org_id, season_id)
    sport = db.get(Sport, season.sport_id)

    teams_by_division: dict[uuid.UUID, list[TeamOut]] = defaultdict(list)
    for team in db.scalars(select(Team).where(Team.season_id == season.id).order_by(Team.name)):
        teams_by_division[team.division_id].append(TeamOut(id=team.id, name=team.name))
    divisions = db.scalars(select(Division).where(Division.season_id == season.id).order_by(Division.name))

    fields = db.execute(
        select(Field, Venue.name)
        .outerjoin(Venue, Venue.id == Field.venue_id)
        .where(Field.organization_id == org_id, Field.sport_id == season.sport_id)
        .order_by(Venue.name, Field.name)
    ).all()
    rules = db.scalars(
        select(SlotRule)
        .where(SlotRule.season_id == season.id)
        .order_by(SlotRule.day_of_week, SlotRule.start_time, SlotRule.field_id)
    ).all()
    days_off = db.scalars(
        select(Unavailability)
        .where(
            Unavailability.organization_id == org_id,
            Unavailability.target_type == "organization",
            Unavailability.specific_date.is_not(None),
            Unavailability.start_time.is_(None),
            Unavailability.specific_date <= season.end_date,
            func.coalesce(Unavailability.end_date, Unavailability.specific_date) >= season.start_date,
        )
        .order_by(Unavailability.specific_date)
    ).all()
    slots, fallback_slots = db.execute(
        select(func.count(TimeSlot.id), func.count(TimeSlot.id).filter(SlotRule.is_fallback))
        .outerjoin(SlotRule, SlotRule.id == TimeSlot.slot_rule_id)
        .where(TimeSlot.season_id == season.id)
    ).one()

    return SetupOut(
        season=SeasonOut(id=season.id, name=season.name, sport=sport.name, start_date=season.start_date,
                         end_date=season.end_date, makeup_weeks=season.makeup_weeks),
        divisions=[_division_out(d, teams_by_division[d.id]) for d in divisions],
        fields=[FieldOut(id=f.id, name=f.name, venue_name=venue) for f, venue in fields],
        slot_rules=[_rule_out(r) for r in rules],
        days_off=[_day_off_out(d) for d in days_off],
        planned_games=planned_game_count(db, season.id),
        slots=slots,
        fallback_slots=fallback_slots,
        default_time_limit_seconds=default_time_limit_seconds(db, season.id),
    )


@router.put("/divisions/{division_id}/rules", response_model=DivisionOut)
def set_division_rules(org_id: uuid.UUID, division_id: uuid.UUID, body: DivisionRulesIn,
                       db: Session = Depends(get_db)):
    division = db.get(Division, division_id)
    if division is None or division.organization_id != org_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Division not found")
    division.meetings_per_opponent = body.meetings_per_opponent
    division.games_per_team = body.games_per_team
    division.max_games_per_week = body.max_games_per_week
    division.allow_back_to_back_days = body.allow_back_to_back_days
    db.commit()
    return _division_out(division, _teams_of(db, division.id))


@router.post("/seasons/{season_id}/slot-rules", response_model=list[SlotRuleOut],
             status_code=status.HTTP_201_CREATED)
def add_game_times(org_id: uuid.UUID, season_id: uuid.UUID, body: GameTimesIn, db: Session = Depends(get_db)):
    """Add one weekly window to several fields and days. Refused if it overlaps game times already set."""
    season = season_in_org(db, org_id, season_id)
    field_ids = list(dict.fromkeys(body.field_ids))
    fields = {f.id: f for f in db.scalars(select(Field).where(Field.id.in_(field_ids)))}
    for field_id in field_ids:
        field = fields.get(field_id)
        if field is None or field.organization_id != org_id:
            raise _unprocessable("One of the chosen fields doesn't exist")
        if field.sport_id != season.sport_id:
            raise _unprocessable(f"{field.name} isn't used for this season's sport")
    if body.division_id is not None:
        division = db.get(Division, body.division_id)
        if division is None or division.season_id != season.id:
            raise _unprocessable("That division isn't in this season")

    new_rules = [
        SlotRule(
            id=uuid.uuid4(),
            organization_id=org_id,
            season_id=season.id,
            field_id=field_id,
            division_id=body.division_id,
            day_of_week=day,
            start_time=body.start_time,
            end_time=body.end_time,
            slot_duration_mins=body.game_length_minutes,
            is_fallback=body.is_fallback,
        )
        for field_id in field_ids
        for day in sorted(set(body.days_of_week))
    ]
    existing = db.scalars(
        select(SlotRule).where(SlotRule.season_id == season.id, SlotRule.field_id.in_(field_ids))
    ).all()
    # Only clashes with the new window count; it can't clash with itself
    # (each field and day appears once).
    new_ids = {rule.id for rule in new_rules}
    clashes = [
        old
        for pair in find_overlapping_rules([_spec(r) for r in [*existing, *new_rules]])
        if any(r.rule_id in new_ids for r in pair)
        for old in pair
        if old.rule_id not in new_ids
    ]
    if clashes:
        described = sorted({
            f"{fields[c.field_id].name} on {DAY_NAMES[c.day_of_week]} {c.start_time:%H:%M}-{c.end_time:%H:%M}"
            for c in clashes
        })
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "These game times overlap ones already set: " + "; ".join(described[:MAX_REPORTED_CLASHES]),
        )

    db.add_all(new_rules)
    db.commit()
    return [_rule_out(rule) for rule in new_rules]


@router.delete("/slot-rules/{rule_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_game_times(org_id: uuid.UUID, rule_id: uuid.UUID, db: Session = Depends(get_db)):
    """Free slots of this rule are removed at the next slot generation; booked ones are reported."""
    rule = db.get(SlotRule, rule_id)
    if rule is None or rule.organization_id != org_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Game times not found")
    db.delete(rule)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/days-off", response_model=DayOffOut, status_code=status.HTTP_201_CREATED)
def add_day_off(org_id: uuid.UUID, body: DayOffIn, db: Session = Depends(get_db)):
    """No games on any field of the organization on these days."""
    reason = (body.reason or "").strip() or None
    end_date = body.end_date if body.end_date != body.start_date else None
    row = Unavailability(organization_id=org_id, target_type="organization", specific_date=body.start_date,
                         end_date=end_date, reason=reason)
    db.add(row)
    db.commit()
    return _day_off_out(row)


@router.delete("/days-off/{day_off_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_day_off(org_id: uuid.UUID, day_off_id: uuid.UUID, db: Session = Depends(get_db)):
    row = db.get(Unavailability, day_off_id)
    if row is None or row.organization_id != org_id or row.target_type != "organization":
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Day off not found")
    db.delete(row)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/seasons/{season_id}/slots", response_model=list[SlotOut])
def list_slots(org_id: uuid.UUID, season_id: uuid.UUID, db: Session = Depends(get_db)):
    """Every generated slot, open or booked, in time order."""
    season_in_org(db, org_id, season_id)
    rows = db.execute(
        select(TimeSlot, Field.name, SlotRule.is_fallback)
        .join(Field, Field.id == TimeSlot.field_id)
        .outerjoin(SlotRule, SlotRule.id == TimeSlot.slot_rule_id)
        .where(TimeSlot.season_id == season_id)
        .order_by(TimeSlot.start_time, Field.name)
    ).all()
    return [
        SlotOut(id=s.id, field_id=s.field_id, field_name=name, start_time=s.start_time, end_time=s.end_time,
                is_fallback=bool(is_fallback), division_id=s.division_id, event_id=s.event_id)
        for s, name, is_fallback in rows
    ]
