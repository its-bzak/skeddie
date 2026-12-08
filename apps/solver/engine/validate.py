"""An independent check of every hard rule on a finished schedule.

Deliberately shares no logic with the solver or the matchup generator: it
works from the league file and the final games and times, so a bug in either
shows up here instead of in a published schedule.
"""

from collections import Counter, defaultdict
from datetime import datetime, time, timedelta
from itertools import combinations

from engine.config import DAY_NAMES, GameWindow, League
from engine.matchups import Game
from engine.slots import Slot, week_of


def validate_schedule(league: League, games: list[Game], assignment: dict[int, Slot]) -> list[str]:
    """Every hard-rule violation, as readable sentences; empty when the schedule is valid."""
    violations: list[str] = []
    violations += _check_matchups(league, games)
    violations += _check_assignment(league, games, assignment)
    if violations:
        return violations

    placed = [(game, assignment[game.index]) for game in games]
    violations += _check_courts(placed)
    violations += _check_teams(placed)
    violations += _check_weekly_caps(league, placed)
    violations += _check_game_windows(league, placed)
    violations += _check_blackouts(league, placed)
    return violations


def _check_matchups(league: League, games: list[Game]) -> list[str]:
    violations = []
    for division in league.season.divisions:
        meetings = league.effective_rules(division).meetings_per_opponent
        division_games = [g for g in games if g.division == division.name]
        unknown = {t for g in division_games for t in (g.home, g.away)} - set(division.teams)
        if unknown:
            violations.append(f"Division {division.name} has games for unknown teams: {', '.join(sorted(unknown))}")
            continue

        hosted = Counter((g.home, g.away) for g in division_games)
        for a, b in combinations(division.teams, 2):
            a_hosts, b_hosts = hosted[(a, b)], hosted[(b, a)]
            if a_hosts + b_hosts != meetings:
                violations.append(f"{a} and {b} meet {a_hosts + b_hosts} times instead of {meetings}")
            elif abs(a_hosts - b_hosts) > 1:
                violations.append(f"{a} hosts {b} {a_hosts} times but {b} hosts {a} {b_hosts} times")
        if any(g.home == g.away for g in division_games):
            violations.append(f"Division {division.name} has a team playing itself")

        home = Counter(g.home for g in division_games)
        away = Counter(g.away for g in division_games)
        for team in division.teams:
            if abs(home[team] - away[team]) > 1:
                violations.append(f"{team} has {home[team]} home and {away[team]} away games")
    return violations


def _check_assignment(league: League, games: list[Game], assignment: dict[int, Slot]) -> list[str]:
    season = league.season
    violations = []
    for game in games:
        slot = assignment.get(game.index)
        if slot is None:
            violations.append(f"{game.home} vs {game.away} ({game.division}) has no time")
        elif not season.start_date <= slot.start.date() <= season.end_date:
            violations.append(f"{game.home} vs {game.away} is on {slot.start:%Y-%m-%d}, outside the season")
    extra = set(assignment) - {game.index for game in games}
    if extra:
        violations.append(f"{len(extra)} times are assigned to games that do not exist")
    return violations


def _check_courts(placed: list[tuple[Game, Slot]]) -> list[str]:
    by_court: dict[tuple[str, str], list[tuple[Game, Slot]]] = defaultdict(list)
    for game, slot in placed:
        by_court[slot.court_key].append((game, slot))
    violations = []
    for (gym, court), court_games in by_court.items():
        for (game_a, a), (game_b, _) in _overlapping(court_games):
            violations.append(
                f"{gym} {court} holds two games at once on {a.start:%Y-%m-%d %H:%M}: "
                f"{game_a.home} vs {game_a.away} and {game_b.home} vs {game_b.away}"
            )
    return violations


def _check_teams(placed: list[tuple[Game, Slot]]) -> list[str]:
    by_team: dict[tuple[str, str], list[tuple[Game, Slot]]] = defaultdict(list)
    for game, slot in placed:
        by_team[(game.division, game.home)].append((game, slot))
        by_team[(game.division, game.away)].append((game, slot))
    violations = []
    for (division, team), team_games in by_team.items():
        for (_, a), (_, b) in _overlapping(team_games):
            violations.append(
                f"{team} ({division}) is in two games at once: {a.start:%Y-%m-%d %H:%M} at {a.gym} {a.court} "
                f"and {b.start:%H:%M} at {b.gym} {b.court}"
            )
    return violations


def _check_weekly_caps(league: League, placed: list[tuple[Game, Slot]]) -> list[str]:
    caps = {d.name: league.effective_rules(d).max_games_per_week for d in league.season.divisions}
    per_week: Counter = Counter()
    for game, slot in placed:
        week = week_of(slot.start.date())
        per_week[(game.division, game.home, week)] += 1
        per_week[(game.division, game.away, week)] += 1
    violations = []
    for (division, team, (year, week)), count in sorted(per_week.items()):
        cap = caps[division]
        if cap is not None and count > cap:
            violations.append(f"{team} ({division}) plays {count} games in week {week} of {year}; the cap is {cap}")
    return violations


def _check_game_windows(league: League, placed: list[tuple[Game, Slot]]) -> list[str]:
    courts_by_gym = {gym.name: gym.courts for gym in league.organization.gyms}

    def inside(slot: Slot, window: GameWindow) -> bool:
        day = slot.start.date()
        return (
            DAY_NAMES[day.weekday()] in window.days
            and slot.gym == window.gym
            and slot.court in (window.courts or courts_by_gym[window.gym])
            and datetime.combine(day, window.start) <= slot.start
            and slot.end <= datetime.combine(day, window.end)
            and slot.end - slot.start == timedelta(minutes=window.game_length_minutes)
        )

    return [
        f"{game.home} vs {game.away} ({game.division}) on {slot.start:%a %Y-%m-%d %H:%M}-{slot.end:%H:%M} at "
        f"{slot.gym} {slot.court} is not inside any game window"
        for game, slot in placed
        if not any(inside(slot, window) for window in league.season.game_windows)
    ]


def _check_blackouts(league: League, placed: list[tuple[Game, Slot]]) -> list[str]:
    # Written apart from slots.py, which applies blackouts: here each blackout is
    # spelled out as concrete intervals on each court it covers.
    courts_by_gym = {gym.name: gym.courts for gym in league.organization.gyms}
    blocked: dict[tuple[str, str], list[tuple[datetime, datetime, str]]] = defaultdict(list)
    for blackout in league.season.blackouts:
        if blackout.gym is None:
            courts = [(gym, court) for gym, gym_courts in courts_by_gym.items() for court in gym_courts]
        else:
            courts = [(blackout.gym, court) for court in blackout.courts or courts_by_gym[blackout.gym]]
        day = blackout.start_date
        while day <= (blackout.end_date or blackout.start_date):
            if blackout.start is None or blackout.end is None:
                start, end = datetime.combine(day, time.min), datetime.combine(day + timedelta(days=1), time.min)
            else:
                start, end = datetime.combine(day, blackout.start), datetime.combine(day, blackout.end)
            for court in courts:
                blocked[court].append((start, end, blackout.name))
            day += timedelta(days=1)

    violations = []
    for game, slot in placed:
        for start, end, name in blocked[slot.court_key]:
            if slot.start < end and start < slot.end:
                violations.append(
                    f"{game.home} vs {game.away} ({game.division}) on {slot.start:%Y-%m-%d %H:%M} at "
                    f"{slot.gym} {slot.court} falls in the blackout {name!r}"
                )
                break
    return violations


def _overlapping(items: list[tuple[Game, Slot]]):
    """Pairs whose half-open [start, end) times overlap."""
    ordered = sorted(items, key=lambda item: item[1].start)
    for i, (game_a, a) in enumerate(ordered):
        for game_b, b in ordered[i + 1:]:
            if b.start >= a.end:
                break
            yield (game_a, a), (game_b, b)
