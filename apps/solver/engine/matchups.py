"""Who plays whom: every pair of teams in a division meets N times.

Ported from v1 (git show v1-archive:apps/solver/services/matchups.py).

Pairings come from N full round robins by the circle method, so a division of
n teams gives each team N x (n - 1) games. Every game also gets a round, in
which each team plays at most once; later slices use rounds to pace games.

Home and away are split per pair: a pair that meets twice has each team home
once. When N is odd, each pair's extra home game is chosen so every team's
season home and away counts differ by at most one.
"""

from collections import Counter, defaultdict
from dataclasses import dataclass


@dataclass(frozen=True)
class Game:
    index: int
    division: str
    home: str
    away: str
    round: int


class MatchupError(ValueError):
    pass


def division_games(division: str, teams: list[str], meetings_per_opponent: int, start_index: int = 0) -> list[Game]:
    """Every game a division plays, with home and away chosen and a round for each."""
    if len(teams) < 2:
        raise MatchupError(f"division {division!r} needs at least 2 teams (has {len(teams)})")
    if meetings_per_opponent < 1:
        raise MatchupError(f"division {division!r}: meetings_per_opponent must be at least 1")

    pairs = pairings(teams, meetings_per_opponent)
    rounds = assign_rounds(pairs)
    return [
        Game(start_index + i, division, home, away, round_number)
        for i, ((home, away), round_number) in enumerate(zip(orient_pairs(pairs), rounds, strict=True))
    ]


def pairings(teams: list[str], meetings_per_opponent: int) -> list[tuple[str, str]]:
    """Unordered pairings, in round order, in which every pair meets `meetings_per_opponent` times."""
    result: list[tuple[str, str]] = []
    for _ in range(meetings_per_opponent):
        result.extend(_circle_method(teams))
    return result


def _circle_method(teams: list[str]) -> list[tuple[str, str]]:
    """Every pair once, in round order: one team stays put while the rest rotate.

    With an odd number of teams a placeholder is added; whoever meets it rests
    that round.
    """
    seats: list[str | None] = list(teams) + ([None] if len(teams) % 2 else [])
    size = len(seats)
    ordered = []
    for _ in range(size - 1):
        for i in range(size // 2):
            a, b = seats[i], seats[size - 1 - i]
            if a is not None and b is not None:
                ordered.append((a, b))
        seats = [seats[0], seats[-1], *seats[1:-1]]
    return ordered


def assign_rounds(pairs: list[tuple[str, str]]) -> list[int]:
    """Give each pairing the lowest round in which neither team already plays.

    On circle-method output this reproduces the circle method's own rounds.
    """
    teams_in_round: list[set[str]] = []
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


def orient_pairs(pairs: list[tuple[str, str]]) -> list[tuple[str, str]]:
    """Choose (home, away) for every meeting, in the order given.

    Each pair's meetings are split evenly between its two teams. A pair that
    meets an odd number of times needs one extra home game; those extras are
    chosen by orient_balanced, which keeps every team's season within one of
    even. Within a pair the host alternates, starting with the team that hosts
    more.
    """
    meetings: dict[frozenset, list[int]] = defaultdict(list)
    for index, pair in enumerate(pairs):
        meetings[frozenset(pair)].append(index)

    odd_pairs = [tuple(sorted(key)) for key, indexes in meetings.items() if len(indexes) % 2]
    extra_host = {
        frozenset(pair): home for pair, (home, _) in zip(odd_pairs, orient_balanced(odd_pairs), strict=True)
    }

    oriented: list[tuple[str, str] | None] = [None] * len(pairs)
    for key, indexes in meetings.items():
        first, second = sorted(key)
        if extra_host.get(key) == second:
            first, second = second, first
        for meeting, index in enumerate(indexes):
            oriented[index] = (first, second) if meeting % 2 == 0 else (second, first)
    return oriented  # type: ignore[return-value]


def orient_balanced(pairs: list[tuple[str, str]]) -> list[tuple[str, str]]:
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
    for team in sorted(t for t, d in degree.items() if d % 2):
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
