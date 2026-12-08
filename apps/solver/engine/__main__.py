"""Command line: schedule a league file and print the result.

    python -m engine examples/sample_league.json [--time-limit 60]

Exit codes: 0 scheduled, 1 the league cannot be scheduled as configured,
2 the league file is missing or invalid.
"""

import argparse
import json
import sys
from itertools import groupby

from pydantic import ValidationError

from engine.config import League, load_league
from engine.schedule import (
    LONG_TIME_LIMIT_FROM_GAMES,
    LONG_TIME_LIMIT_SECONDS,
    SHORT_TIME_LIMIT_SECONDS,
    ScheduleOutcome,
    schedule_league,
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m engine", description="Build a schedule from a league file.")
    parser.add_argument("league_file", help="path to the league JSON file")
    parser.add_argument(
        "--time-limit", type=float, default=None,
        help=f"most seconds the solver may take (default {SHORT_TIME_LIMIT_SECONDS}, or {LONG_TIME_LIMIT_SECONDS} "
             f"for leagues of {LONG_TIME_LIMIT_FROM_GAMES} games or more)",
    )
    args = parser.parse_args(argv)

    try:
        league = load_league(args.league_file)
    except OSError as exc:
        print(f"Could not read {args.league_file}: {exc.strerror or exc}", file=sys.stderr)
        return 2
    except json.JSONDecodeError as exc:
        print(f"{args.league_file} is not valid JSON: {exc}", file=sys.stderr)
        return 2
    except ValidationError as exc:
        print(f"{args.league_file} has problems:", file=sys.stderr)
        for error in exc.errors():
            where = " > ".join(str(part) for part in error["loc"]) or "(top level)"
            print(f"  - {where}: {error['msg'].removeprefix('Value error, ')}", file=sys.stderr)
        return 2

    outcome = schedule_league(league, time_limit_seconds=args.time_limit)
    if not outcome.ok:
        print(f"Could not schedule {league.season.name}:", file=sys.stderr)
        for issue in outcome.issues:
            print(f"  - {issue}", file=sys.stderr)
        return 1

    print(format_schedule(league, outcome))
    return 0


def format_schedule(league: League, outcome: ScheduleOutcome) -> str:
    divisions = league.season.divisions
    lines = [
        f"{league.organization.name}: {league.season.name}",
        f"{len(outcome.games)} games for {sum(len(d.teams) for d in divisions)} teams in {len(divisions)} "
        "divisions. Home team first.",
        *format_quality(league, outcome),
    ]
    placed = sorted(
        ((outcome.assignment[game.index], game) for game in outcome.games),
        key=lambda item: (item[0].start, item[0].gym, item[0].court),
    )
    for day, day_games in groupby(placed, key=lambda item: item[0].start.date()):
        lines.append("")
        lines.append(f"{day:%a %Y-%m-%d}")
        for slot, game in day_games:
            lines.append(
                f"  {slot.start:%H:%M}-{slot.end:%H:%M}  {slot.gym}, {slot.court}  "
                f"[{game.division}]  {game.home} vs {game.away}"
            )
    return "\n".join(lines)


def format_quality(league: League, outcome: ScheduleOutcome) -> list[str]:
    quality = outcome.quality
    if quality is None:
        return []
    if quality.proven_best:
        verdict = f"Proven best in {outcome.solve_seconds:.1f} s."
    else:
        verdict = f"Best found in {outcome.solve_seconds:.1f} s; the time limit ran out before it was proven best."
    weeknights = (
        f"  Weeknight games: {quality.weeknight_games} "
        f"(most for one team: {quality.most_weeknight_games_for_one_team})"
    )
    if any(league.effective_rules(d).weeknight_games_per_week is not None for d in league.season.divisions):
        weeknights += f", {quality.games_over_weeknight_allowance} over the weekly allowance"
    return [
        verdict,
        f"  Doubleheaders: {quality.doubleheaders}",
        weeknights,
        f"  Off-pace games: {quality.off_pace_games}",
    ]


if __name__ == "__main__":
    sys.exit(main())
