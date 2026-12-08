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

Round windows (ported from v1): every game has a round, in which each team
plays once. The solver first lets each game use only the weeks of its round's
share of the season, widened by ROUND_WINDOW_SLACK_WEEKS on each side. That
shrinks the model several-fold and steers it toward an even pace. Windows are
a search shortcut, not a rule: if the restricted model has no schedule, or
finds none in time, the full model is solved for the rest of the time limit.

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
from engine.quality import Week, pace_band, pace_weeks
from engine.slots import Slot, is_weeknight, week_of

TeamKey = tuple[str, str]  # (division, team): team names are unique only within a division
# Measured on examples/benchmark_league.json at 60 s: no slack gave 23 weeknight games (20 is the minimum) and
# no off-pace games; one week of slack gave 36 and 38; two weeks gave 52 and 73.
ROUND_WINDOW_SLACK_WEEKS = 0
SOLVER_WORKERS = 8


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
    def day(self) -> date:
        return self.start.date()

    @property
    def week(self) -> Week:
        return week_of(self.start.date())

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


def round_windows(games: list[Game], slots: list[Slot]) -> dict[int, tuple[Week, Week]]:
    """The first and last week each game may use: its round's share of the pace weeks, plus slack."""
    weeks = pace_weeks(slots)
    rounds: dict[str, int] = defaultdict(int)
    for game in games:
        rounds[game.division] = max(rounds[game.division], game.round + 1)
    windows = {}
    for game in games:
        count, total = rounds[game.division], len(weeks)
        first = game.round * total // count
        last = max(first, -(-(game.round + 1) * total // count) - 1)
        windows[game.index] = (
            weeks[max(0, first - ROUND_WINDOW_SLACK_WEEKS)],
            weeks[min(total - 1, last + ROUND_WINDOW_SLACK_WEEKS)],
        )
    return windows


def solve(
    games: list[Game],
    slots: list[Slot],
    rules: dict[str, EffectiveRules],
    time_limit_seconds: float,
    use_round_windows: bool = True,
) -> SolveResult:
    """`rules` maps each division to its effective rules. The time limit includes building the models.

    With round windows, a windowed schedule is final when it scores 0 (nothing can beat it) or used the whole
    time limit. Otherwise the rest of the time goes to the full model, started from that schedule, which can
    improve it and prove it best for the whole season.
    """
    started = time.monotonic()
    deadline = started + time_limit_seconds

    def finish(result: SolveResult) -> SolveResult:
        result.wall_seconds = time.monotonic() - started
        return result

    windowed = None
    if use_round_windows:
        windowed = _solve_model(games, slots, rules, deadline, round_windows(games, slots))
        # Optimal inside the windows is not proof for the whole season; a perfect score is.
        windowed.proven_best = windowed.found and windowed.objective == 0
        if windowed.proven_best or time.monotonic() >= deadline:
            return finish(windowed if windowed.found else SolveResult("timeout"))

    hint = windowed.assignment if windowed is not None and windowed.found else None
    result = _solve_model(games, slots, rules, deadline, None, hint)
    if windowed is not None and windowed.found and (not result.found or windowed.objective < result.objective):
        return finish(windowed)
    return finish(result)


def _solve_model(
    games: list[Game],
    slots: list[Slot],
    rules: dict[str, EffectiveRules],
    deadline: float,
    windows: dict[int, tuple[Week, Week]] | None,
    hint: dict[int, Slot] | None = None,
) -> SolveResult:
    """One CP-SAT solve that ends by `deadline` (time.monotonic). `windows` limits each game's weeks; `hint` is
    a schedule to start the search from."""
    blocks = time_blocks(slots)
    model = cp_model.CpModel()

    # One variable per game and block the game may use.
    options: dict[int, list[tuple[TimeBlock, cp_model.IntVar]]] = {}
    in_block: dict[int, list[cp_model.IntVar]] = defaultdict(list)
    for game in games:
        allowed = blocks
        if windows is not None:
            first, last = windows[game.index]
            allowed = [block for block in blocks if first <= block.week <= last]
        if not allowed:
            return SolveResult("infeasible")
        options[game.index] = [(block, model.new_bool_var("")) for block in allowed]
        model.add_exactly_one(var for _, var in options[game.index])
        for block, var in options[game.index]:
            in_block[block.index].append(var)
            if hint is not None:
                hinted = hint[game.index]
                model.add_hint(var, (block.start, block.end) == (hinted.start, hinted.end))
    for block in blocks:
        if len(in_block[block.index]) > len(block.slots):
            model.add(_sum(in_block[block.index]) <= len(block.slots))

    games_by_team: dict[TeamKey, list[Game]] = defaultdict(list)
    for game in games:
        games_by_team[(game.division, game.home)].append(game)
        games_by_team[(game.division, game.away)].append(game)

    covering = [
        [block.index for block in blocks if block.start <= moment < block.end]
        for moment in sorted({block.start for block in blocks})
    ]

    weeks = pace_weeks(slots)
    checkpoints = len(weeks) - 1
    weights = Weights.for_checkpoints(checkpoints)
    costs: list[cp_model.LinearExprT] = []
    most_weeknights = {division: model.new_int_var(0, len(games), "") for division in rules}

    for (division, _team), team_games in games_by_team.items():
        total = len(team_games)
        entries = [entry for game in team_games for entry in options[game.index]]
        by_block: dict[int, list[cp_model.IntVar]] = defaultdict(list)
        by_day: dict[date, list[cp_model.IntVar]] = defaultdict(list)
        for block, var in entries:
            by_block[block.index].append(var)
            by_day[block.day].append(var)

        for moment_blocks in covering:
            at_moment = [var for index in moment_blocks for var in by_block.get(index, [])]
            if len(at_moment) > 1:
                model.add_at_most_one(at_moment)

        day_count = {day: _count(model, lits, total) for day, lits in by_day.items()}
        days_by_week: dict[Week, list[date]] = defaultdict(list)
        for day in day_count:
            days_by_week[week_of(day)].append(day)
        week_count = {week: _count(model, [day_count[d] for d in days], total) for week, days in days_by_week.items()}

        cap = rules[division].max_games_per_week
        if cap is not None:
            for count in week_count.values():
                model.add(count <= cap)

        # Tier 1: doubleheaders.
        for day, count in day_count.items():
            if len(by_day[day]) > 1:
                extra = model.new_int_var(0, total, "")
                model.add(extra >= count - 1)
                costs.append(weights.doubleheader * extra)

        # Tier 2: spread weeknights fairly (each division's most is minimized below).
        weeknight_lits = [var for block, var in entries if block.weeknight]
        if weeknight_lits:
            model.add(most_weeknights[division] >= _sum(weeknight_lits))

        # Tier 3: even pace. Games in weeks that are not pace weeks count toward the next checkpoint.
        for checkpoint in range(1, checkpoints + 1):
            played = _sum([count for week, count in week_count.items() if week <= weeks[checkpoint - 1]])
            low, high = pace_band(total, checkpoint, len(weeks))
            off_pace = model.new_int_var(0, total, "")
            model.add(off_pace >= low - played)
            model.add(off_pace >= played - high)
            costs.append(weights.pace * off_pace)

    # Tier 2: weeknight games, the weekly allowance, and the fairness maximum.
    weeknight_by_division_week: dict[tuple[str, Week], list[cp_model.IntVar]] = defaultdict(list)
    for game in games:
        for block, var in options[game.index]:
            if block.weeknight:
                weeknight_by_division_week[(game.division, block.week)].append(var)
    all_weeknights = [var for lits in weeknight_by_division_week.values() for var in lits]
    costs.append(weights.weeknight * _sum(all_weeknights))
    costs.extend(weights.weeknight * most for most in most_weeknights.values())
    for (division, _week), lits in weeknight_by_division_week.items():
        allowance = rules[division].weeknight_games_per_week
        if allowance is not None and len(lits) > allowance:
            over = model.new_int_var(0, len(lits), "")
            model.add(over >= _sum(lits) - allowance)
            costs.append(weights.weeknight * over)

    model.minimize(_sum(costs))

    remaining = deadline - time.monotonic()
    if remaining <= 0:
        return SolveResult("timeout")
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = remaining
    # Measured on examples/benchmark_league.json (410 games), 60 s each: presolve
    # off beat presolve on, and 8 workers beat the default of one per core (20 here).
    solver.parameters.cp_model_presolve = False
    solver.parameters.num_workers = SOLVER_WORKERS
    status = solver.solve(model)

    if status in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        assignment: dict[int, Slot] = {}
        free = {block.index: list(block.slots) for block in blocks}
        for game in games:
            # Hand out each block's courts in order; any court at this time satisfies every rule.
            block = next(block for block, var in options[game.index] if solver.value(var))
            assignment[game.index] = free[block.index].pop(0)
        return SolveResult(
            "found", assignment, proven_best=status == cp_model.OPTIMAL, objective=round(solver.objective_value)
        )
    if status == cp_model.INFEASIBLE:
        return SolveResult("infeasible")
    if status == cp_model.UNKNOWN:
        return SolveResult("timeout")
    raise RuntimeError(f"CP-SAT rejected the model: {solver.status_name(status)}")


def _sum(terms: list) -> cp_model.LinearExprT:
    return cp_model.LinearExpr.sum(terms) if terms else 0


def _count(model: cp_model.CpModel, terms: list, upper: int) -> cp_model.LinearExprT:
    """One variable equal to sum(terms), so every constraint that counts the same games shares it."""
    if len(terms) == 1:
        return terms[0]
    count = model.new_int_var(0, upper, "")
    model.add(count == _sum(terms))
    return count
