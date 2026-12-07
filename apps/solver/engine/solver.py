"""Assign every game to one slot with Google OR-Tools CP-SAT.

Slots with the same start and end are interchangeable for every rule below
(only the court differs), so the model works on "time blocks" whose capacity
is the number of such slots, and concrete courts are handed out afterwards.
This removes the symmetry between identical courts, which otherwise
multiplies the search space by the number of courts (ported from v1).

Hard rules only (this slice has no soft goals, so the first valid schedule
the solver finds is returned):
  * every game gets exactly one time block, and a block holds at most as many
    games as it has courts;
  * no team is in two overlapping games. For each distinct start time, a team
    plays at most one game among the blocks covering that moment. Two
    half-open intervals overlap exactly when one contains the other's start,
    so this is exact for any game lengths;
  * a team plays at most its division's max_games_per_week games in each
    Monday-Sunday week, when the division has a cap.
"""

import time
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime

from ortools.sat.python import cp_model

from engine.matchups import Game
from engine.slots import Slot, week_of

TeamKey = tuple[str, str]  # (division, team): team names are unique only within a division


@dataclass
class SolveResult:
    status: str  # found | infeasible | timeout
    assignment: dict[int, Slot] = field(default_factory=dict)  # game index -> slot
    wall_seconds: float = 0.0

    @property
    def found(self) -> bool:
        return self.status == "found"


@dataclass(frozen=True)
class TimeBlock:
    index: int
    start: datetime
    end: datetime
    slots: tuple[Slot, ...]  # the interchangeable courts at this time


def time_blocks(slots: list[Slot]) -> list[TimeBlock]:
    grouped: dict[tuple[datetime, datetime], list[Slot]] = defaultdict(list)
    for slot in slots:
        grouped[(slot.start, slot.end)].append(slot)
    return [
        TimeBlock(i, start, end, tuple(members))
        for i, ((start, end), members) in enumerate(sorted(grouped.items()))
    ]


def solve(
    games: list[Game],
    slots: list[Slot],
    weekly_caps: dict[str, int | None],
    time_limit_seconds: float,
) -> SolveResult:
    """weekly_caps maps each division to its max_games_per_week (None = no cap)."""
    started = time.monotonic()
    blocks = time_blocks(slots)
    model = cp_model.CpModel()

    plays = {
        (game.index, block.index): model.new_bool_var(f"g{game.index}_b{block.index}")
        for game in games
        for block in blocks
    }

    for game in games:
        model.add_exactly_one(plays[game.index, block.index] for block in blocks)
    for block in blocks:
        model.add(sum(plays[game.index, block.index] for game in games) <= len(block.slots))

    games_by_team: dict[TeamKey, list[Game]] = defaultdict(list)
    for game in games:
        games_by_team[(game.division, game.home)].append(game)
        games_by_team[(game.division, game.away)].append(game)

    covering = [
        [block for block in blocks if block.start <= moment < block.end]
        for moment in sorted({block.start for block in blocks})
    ]

    blocks_by_week: dict[tuple[int, int], list[TimeBlock]] = defaultdict(list)
    for block in blocks:
        blocks_by_week[week_of(block.start.date())].append(block)

    for (division, _team), team_games in games_by_team.items():
        for moment_blocks in covering:
            model.add_at_most_one(plays[g.index, b.index] for g in team_games for b in moment_blocks)

        cap = weekly_caps.get(division)
        if cap is not None:
            for week_blocks in blocks_by_week.values():
                model.add(sum(plays[g.index, b.index] for g in team_games for b in week_blocks) <= cap)

    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = time_limit_seconds
    # With no objective, presolve's analysis only delays the first solution.
    # Measured on examples/sample_league.json: about 13 s with presolve, about 4 s
    # without. Re-measure when soft goals add an objective.
    solver.parameters.cp_model_presolve = False
    status = solver.solve(model)
    elapsed = time.monotonic() - started

    if status in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        assignment: dict[int, Slot] = {}
        for block in blocks:
            chosen = [game for game in games if solver.value(plays[game.index, block.index])]
            # Hand out the block's courts in order; any court at this time satisfies every rule.
            for game, slot in zip(chosen, block.slots, strict=False):
                assignment[game.index] = slot
        return SolveResult("found", assignment, elapsed)
    if status == cp_model.INFEASIBLE:
        return SolveResult("infeasible", wall_seconds=elapsed)
    if status == cp_model.UNKNOWN:
        return SolveResult("timeout", wall_seconds=elapsed)
    raise RuntimeError(f"CP-SAT rejected the model: {solver.status_name(status)}")
