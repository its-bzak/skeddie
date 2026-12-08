"""Schedule a league end to end.

    league file -> matchups -> slots -> precheck -> solve -> validate -> quality
"""

from dataclasses import dataclass, field

from engine.config import League
from engine.matchups import Game, division_games
from engine.precheck import precheck
from engine.quality import ScheduleQuality, measure
from engine.slots import Slot, generate_slots
from engine.solver import solve
from engine.validate import validate_schedule

DEFAULT_TIME_LIMIT_SECONDS = 60


@dataclass
class ScheduleOutcome:
    status: str  # scheduled | precheck_failed | infeasible | timeout
    games: list[Game]
    slots: list[Slot]
    assignment: dict[int, Slot] = field(default_factory=dict)  # game index -> slot
    issues: list[str] = field(default_factory=list)
    solve_seconds: float = 0.0
    quality: ScheduleQuality | None = None  # set when scheduled

    @property
    def ok(self) -> bool:
        return self.status == "scheduled"


class ScheduleIntegrityError(RuntimeError):
    """The solver produced a schedule that breaks a hard rule. This is a bug in the engine."""

    def __init__(self, violations: list[str]):
        self.violations = violations
        super().__init__("Solver output failed validation:\n" + "\n".join(f"  - {v}" for v in violations))


def build_games(league: League) -> list[Game]:
    games: list[Game] = []
    for division in league.season.divisions:
        meetings = league.effective_rules(division).meetings_per_opponent
        games += division_games(division.name, division.teams, meetings, start_index=len(games))
    return games


def schedule_league(league: League, time_limit_seconds: float = DEFAULT_TIME_LIMIT_SECONDS) -> ScheduleOutcome:
    games = build_games(league)
    slots = generate_slots(league)

    problems = precheck(league, games, slots)
    if problems:
        return ScheduleOutcome("precheck_failed", games, slots, issues=problems)

    rules = {d.name: league.effective_rules(d) for d in league.season.divisions}
    result = solve(games, slots, rules, time_limit_seconds)
    if result.status == "infeasible":
        return ScheduleOutcome(
            "infeasible", games, slots, solve_seconds=result.wall_seconds,
            issues=["No schedule can satisfy every rule. Add game times or courts, raise max_games_per_week, "
                    "lengthen the season, or shorten the blackouts."],
        )
    if result.status == "timeout":
        return ScheduleOutcome(
            "timeout", games, slots, solve_seconds=result.wall_seconds,
            issues=[f"No schedule was found within {time_limit_seconds:g} seconds. Try a longer time limit."],
        )

    violations = validate_schedule(league, games, result.assignment)
    if violations:
        raise ScheduleIntegrityError(violations)
    return ScheduleOutcome(
        "scheduled", games, slots, result.assignment, solve_seconds=result.wall_seconds,
        quality=measure(games, result.assignment, slots, rules, result.proven_best),
    )
