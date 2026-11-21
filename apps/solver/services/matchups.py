"""Who plays whom: one-on-one matchups for each division.

A division either sets meetings_per_opponent (m), so every pair meets m times
and each team plays g = m x (n - 1) games, or sets games_per_team (g)
directly for a partial round robin. For a division of n teams that each play
g games:

* every pair of teams meets g // (n - 1) times (full round robins), and
* the remaining r = g % (n - 1) games per team come from a circulant pattern
  (each team plays its r nearest neighbours in a fixed order), which gives
  every team exactly r extra games with no repeated pairing.

So every team plays exactly g games. That is impossible when n * g is odd
(every game uses two teams), and those divisions are rejected.

Every game also gets a round: within a round each team plays at most once.
Full round robins follow the circle method (n - 1 rounds for even n, n for odd
n, where one team rests each round); the circulant extras take a few more
rounds. The solver uses rounds to keep each game near its share of the season.

Home/away is split per pair: when two teams meet twice, each hosts once (see
orient_pairs). Each team's season home and away counts differ by at most one.
"""

import uuid
from collections import Counter, defaultdict
from dataclasses import dataclass

from services.problem import DivisionInfo, FixedGame


@dataclass(frozen=True)
class Game:
    index: int
    division_id: uuid.UUID
    home_team_id: uuid.UUID
    away_team_id: uuid.UUID
    # Round `round` of `rounds` in the division's full matchup plan.
    round: int = 0
    rounds: int = 1


class MatchupError(ValueError):
    pass


def pairings(team_ids: list[uuid.UUID], games_per_team: int) -> list[tuple[uuid.UUID, uuid.UUID]]:
    """Unordered pairings in which every team appears exactly `games_per_team` times."""
    n = len(team_ids)
    if n < 2:
        raise MatchupError(f"needs at least 2 teams (has {n})")
    if games_per_team < 1:
        raise MatchupError("games_per_team must be at least 1")
    if (n * games_per_team) % 2:
        raise MatchupError(
            f"{n} teams x {games_per_team} games is odd, so every team cannot play the same number "
            "of games; change games_per_team or the number of teams"
        )

    teams = list(team_ids)
    full_cycles, remainder = divmod(games_per_team, n - 1)
    result: list[tuple[uuid.UUID, uuid.UUID]] = []

    for _ in range(full_cycles):
        result.extend(_circle_method(teams))

    # Offsets 1..remainder//2 each add 2 games per team; for odd remainders
    # (only possible when n is even) the "opposite" pairing adds 1 more.
    for offset in range(1, remainder // 2 + 1):
        result.extend((teams[i], teams[(i + offset) % n]) for i in range(n))
    if remainder % 2:
        result.extend((teams[i], teams[i + n // 2]) for i in range(n // 2))

    return result


def _circle_method(teams: list[uuid.UUID]) -> list[tuple[uuid.UUID, uuid.UUID]]:
    """Every pair once, in round order: one team stays put while the rest rotate.

    With an odd number of teams a placeholder is added; whoever meets it rests
    that round.
    """
    seats: list[uuid.UUID | None] = list(teams) + ([None] if len(teams) % 2 else [])
    size = len(seats)
    ordered = []
    for _ in range(size - 1):
        for i in range(size // 2):
            home, away = seats[i], seats[size - 1 - i]
            if home is not None and away is not None:
                ordered.append((home, away))
        seats = [seats[0], seats[-1], *seats[1:-1]]
    return ordered


def assign_rounds(pairs: list[tuple[uuid.UUID, uuid.UUID]]) -> list[int]:
    """Give each pairing the lowest round in which neither team already plays.

    On circle-method output this reproduces the circle method's own rounds.
    """
    teams_in_round: list[set[uuid.UUID]] = []
    rounds = []
    for a, b in pairs:
        chosen = next(
            (r for r, busy in enumerate(teams_in_round) if a not in busy and b not in busy),
            len(teams_in_round),
        )
        if chosen == len(teams_in_round):
            teams_in_round.append(set())
        teams_in_round[chosen].update((a, b))
        rounds.append(chosen)
    return rounds


def orient_balanced(pairs: list[tuple[uuid.UUID, uuid.UUID]]) -> list[tuple[uuid.UUID, uuid.UUID]]:
    """Choose (home, away) for every pairing so each team's home/away counts differ by <= 1.

    Teams with an odd number of games are joined to a dummy vertex so every
    degree is even; an Euler circuit then enters and leaves each team equally
    often. Dropping the dummy edges shifts each team by at most one.
    """
    dummy = object()
    edges: list[tuple[object, object]] = list(pairs)
    degree: Counter = Counter()
    for a, b in pairs:
        degree[a] += 1
        degree[b] += 1
    for team in sorted((t for t, d in degree.items() if d % 2), key=str):
        edges.append((team, dummy))

    adjacency: dict[object, list[tuple[int, object]]] = defaultdict(list)
    for index, (a, b) in enumerate(edges):
        adjacency[a].append((index, b))
        adjacency[b].append((index, a))

    used = [False] * len(edges)
    oriented: list[tuple[object, object] | None] = [None] * len(edges)
    cursor: dict[object, int] = defaultdict(int)

    # Hierholzer: every closed trail is balanced at each vertex, so orienting
    # edges in the direction they are first walked keeps in == out.
    for start in sorted(adjacency, key=lambda v: (v is dummy, str(v))):
        stack = [start]
        while stack:
            vertex = stack[-1]
            edges_here = adjacency[vertex]
            while cursor[vertex] < len(edges_here) and used[edges_here[cursor[vertex]][0]]:
                cursor[vertex] += 1
            if cursor[vertex] == len(edges_here):
                stack.pop()
                continue
            index, other = edges_here[cursor[vertex]]
            used[index] = True
            oriented[index] = (vertex, other)
            stack.append(other)

    return [oriented[i] for i in range(len(pairs))]  # type: ignore[misc]


def orient_pairs(pairs: list[tuple[uuid.UUID, uuid.UUID]]) -> list[tuple[uuid.UUID, uuid.UUID]]:
    """Choose (home, away) for every meeting, in the order given (docs/MVP.md E14, AD2).

    Each pair's meetings are split evenly between its two teams, so a pair
    that meets twice has each team home once. A pair that meets an odd number
    of times needs one extra home game; those extras are chosen by
    orient_balanced, which keeps every team's season within one of even.
    Within a pair the host alternates, starting with the team that hosts more.
    """
    meetings: dict[frozenset, list[int]] = defaultdict(list)
    for index, pair in enumerate(pairs):
        meetings[frozenset(pair)].append(index)

    odd_pairs = [tuple(sorted(key, key=str)) for key, indexes in meetings.items() if len(indexes) % 2]
    extra_host = {
        frozenset(pair): home for pair, (home, _) in zip(odd_pairs, orient_balanced(odd_pairs), strict=True)
    }

    oriented: list[tuple[uuid.UUID, uuid.UUID] | None] = [None] * len(pairs)
    for key, indexes in meetings.items():
        first, second = sorted(key, key=str)
        if extra_host.get(key) == second:
            first, second = second, first
        for meeting, index in enumerate(indexes):
            oriented[index] = (first, second) if meeting % 2 == 0 else (second, first)
    return oriented  # type: ignore[return-value]


def division_games(
    division: DivisionInfo,
    fixed_games: list[FixedGame],
    start_index: int = 0,
) -> list[Game]:
    """Games still to schedule for a division, after removing Published ones.

    Raises MatchupError if the division cannot be scheduled as configured or
    its Published games do not fit the matchup plan.
    """
    games_per_team = division.planned_games_per_team
    if games_per_team is None:
        raise MatchupError("has no game count set: choose meetings per opponent or games per team")

    pairs = pairings(sorted(division.team_ids, key=str), games_per_team)
    rounds = assign_rounds(pairs)
    total_rounds = max(rounds) + 1
    planned = list(zip(orient_pairs(pairs), rounds, strict=True))

    # Each Published game uses up a planned meeting of its two teams: one with
    # the same host if there is one, so the home/away split is kept.
    for game in fixed_games:
        same_host = (game.home_team_id, game.away_team_id)
        key = frozenset(same_host)
        match = next((i for i, (pair, _) in enumerate(planned) if pair == same_host), None)
        if match is None:
            match = next((i for i, (pair, _) in enumerate(planned) if frozenset(pair) == key), None)
        if match is None:
            raise MatchupError(
                "has Published games that do not fit its matchup plan (an extra meeting between two "
                "teams); cancel or unpublish them before rescheduling"
            )
        del planned[match]

    return [
        Game(start_index + i, division.id, home, away, round_number, total_rounds)
        for i, ((home, away), round_number) in enumerate(planned)
    ]
