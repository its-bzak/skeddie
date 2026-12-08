"""Assign every game to one slot with Google OR-Tools CP-SAT.

Slots with the same start and end are interchangeable for every rule below
(only the court differs), so the model works on "time blocks" whose capacity
is the number of such slots, and concrete courts are handed out afterwards.
This removes the symmetry between identical courts, which otherwise
multiplies the search space by the number of courts (ported from v1).

Hard rules:
  * every game gets exactly one time block, and a block holds at most as many
    games as it has courts;
  * no team is in two overlapping games. For each distinct start time, a team
    plays at most one game among the blocks covering that moment. Two
    half-open intervals overlap exactly when one contains the other's start,
    so this is exact for any game lengths;
  * a team plays at most its division's max_games_per_week games in each
    Monday-Sunday week, when the division has a cap.

Soft goals, minimized in tiers (heaviest first):
  1. doubleheaders: each extra game a team plays on a day it already plays;
  2. weeknights: each weeknight game, each weeknight game beyond a division's
     weekly allowance, and the most weeknight games any one team of a division
     has (so weeknights are spread fairly);
  3. pacing: each game a team is ahead of or behind an even pace at each
     checkpoint (the band is defined in quality.py).
The weights make one unit of a tier cost more than moving a single game can
save in all the lower tiers together, so a single weighted solve keeps the
order: for example, weeknights are used only when weekend capacity runs out.

Each team's games per day and per week are counted once and shared by the
weekly cap and every soft goal, which keeps the model small (as in v1).
"""

import time
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime

from ortools.sat.python import cp_model

from engine.config import EffectiveRules
from engine.matchups import Game
from engine.quality import pace_band, pace_weeks
from engine.slots import Slot, is_weeknight, week_of

TeamKey = tuple[str, str]  # (division, team): team names are unique only within a division


@dataclass
class SolveResult:
    status: str  # found | infeasible | timeout
    assignment: dict[int, Slot] = field(default_factory=dict)  # game index -> slot
    proven_best: bool = False  # no better schedule exists under the current rules
    objective: int = 0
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

    @property
    def weeknight(self) -> bool:
        return is_weeknight(self.slots[0])


@dataclass(frozen=True)
class Weights:
    """Objective weights, tiered so a higher tier always outweighs what one game move can change below it."""

    pace: int
    weeknight: int
    doubleheader: int

    @classmethod
    def for_checkpoints(cls, checkpoints: int) -> "Weights":
        # Moving one game shifts two teams' pace by at most one game at each checkpoint.
        most_pace_change = 2 * checkpoints
        weeknight = most_pace_change + 1
        # ...and changes at most three weeknight terms: the total, an allowance overrun and a division's most.
        doubleheader = 3 * weeknight + most_pace_change + 1
        return cls(pace=1, weeknight=weeknight, doubleheader=doubleheader)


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
    rules: dict[str, EffectiveRules],
    time_limit_seconds: float,
) -> SolveResult:
    """`rules` maps each division to its effective rules."""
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
    blocks_by_day: dict[date, list[TimeBlock]] = defaultdict(list)
    for block in blocks:
        blocks_by_day[block.start.date()].append(block)
    weeknight_blocks = [block for block in blocks if block.weeknight]

    weeks = pace_weeks(slots)
    checkpoints = len(weeks) - 1
    weights = Weights.for_checkpoints(checkpoints)
    costs: list[cp_model.LinearExprT] = []

    def weeknight_games(of_games: list[Game]) -> cp_model.LinearExprT:
        return sum(plays[g.index, b.index] for g in of_games for b in weeknight_blocks)

    most_weeknights = {
        division: model.new_int_var(0, len(games), f"most_weeknights_{division}") for division in rules
    }

    for (division, _team), team_games in games_by_team.items():
        total = len(team_games)
        for moment_blocks in covering:
            model.add_at_most_one(plays[g.index, b.index] for g in team_games for b in moment_blocks)

        day_count = {
            day: _count(model, [plays[g.index, b.index] for g in team_games for b in day_blocks], total)
            for day, day_blocks in blocks_by_day.items()
        }
        days_by_week: dict[tuple[int, int], list[date]] = defaultdict(list)
        for day in day_count:
            days_by_week[week_of(day)].append(day)
        week_count = {
            week: _count(model, [day_count[day] for day in days], total) for week, days in days_by_week.items()
        }

        cap = rules[division].max_games_per_week
        if cap is not None:
            for count in week_count.values():
                model.add(count <= cap)

        # Tier 1: doubleheaders.
        for count in day_count.values():
            extra = model.new_int_var(0, total, "")
            model.add(extra >= count - 1)
            costs.append(weights.doubleheader * extra)

        # Tier 2: spread weeknights fairly (the division's most is minimized below).
        model.add(most_weeknights[division] >= weeknight_games(team_games))

        # Tier 3: even pace. Games in weeks that are not pace weeks count toward the next checkpoint.
        for checkpoint in range(1, checkpoints + 1):
            played = sum(count for week, count in week_count.items() if week <= weeks[checkpoint - 1])
            low, high = pace_band(total, checkpoint, len(weeks))
            off_pace = model.new_int_var(0, total, "")
            model.add(off_pace >= low - played)
            model.add(off_pace >= played - high)
            costs.append(weights.pace * off_pace)

    # Tier 2: weeknight games, the weekly allowance, and the fairness maximum.
    costs.append(weights.weeknight * weeknight_games(games))
    costs.extend(weights.weeknight * most for most in most_weeknights.values())
    weeknight_blocks_by_week: dict[tuple[int, int], list[TimeBlock]] = defaultdict(list)
    for block in weeknight_blocks:
        weeknight_blocks_by_week[week_of(block.start.date())].append(block)
    for division, division_rules in rules.items():
        allowance = division_rules.weeknight_games_per_week
        if allowance is None:
            continue
        division_games = [g for g in games if g.division == division]
        for week_blocks in weeknight_blocks_by_week.values():
            in_week = sum(plays[g.index, b.index] for g in division_games for b in week_blocks)
            over = model.new_int_var(0, len(division_games), "")
            model.add(over >= in_week - allowance)
            costs.append(weights.weeknight * over)

    model.minimize(sum(costs))

    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = time_limit_seconds
    # Measured on the slice 1 sample with no objective: about 13 s with presolve,
    # about 4 s without. Re-measured with the objective on the benchmark league.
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
        return SolveResult(
            "found", assignment, proven_best=status == cp_model.OPTIMAL,
            objective=round(solver.objective_value), wall_seconds=elapsed,
        )
    if status == cp_model.INFEASIBLE:
        return SolveResult("infeasible", wall_seconds=elapsed)
    if status == cp_model.UNKNOWN:
        return SolveResult("timeout", wall_seconds=elapsed)
    raise RuntimeError(f"CP-SAT rejected the model: {solver.status_name(status)}")


def _count(model: cp_model.CpModel, terms: list, upper: int) -> cp_model.LinearExprT:
    """One variable equal to sum(terms), so every constraint that counts the same games shares it."""
    if len(terms) == 1:
        return terms[0]
    count = model.new_int_var(0, upper, "")
    model.add(count == sum(terms))
    return count
