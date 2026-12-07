from collections import Counter, defaultdict
from itertools import combinations

import pytest

from engine.matchups import MatchupError, division_games


def team_names(count: int) -> list[str]:
    return [f"Team {i}" for i in range(1, count + 1)]


@pytest.mark.parametrize("meetings", [1, 2, 3])
@pytest.mark.parametrize("team_count", range(2, 13))
def test_every_pair_meets_the_set_number_of_times(team_count, meetings):
    teams = team_names(team_count)
    games = division_games("D", teams, meetings)

    assert len(games) == meetings * team_count * (team_count - 1) // 2
    met = Counter(frozenset((g.home, g.away)) for g in games)
    assert all(met[frozenset(pair)] == meetings for pair in combinations(teams, 2))
    assert all(g.home != g.away for g in games)


@pytest.mark.parametrize("meetings", [1, 2, 3])
@pytest.mark.parametrize("team_count", range(2, 13))
def test_home_and_away_are_split_per_pair_and_per_season(team_count, meetings):
    teams = team_names(team_count)
    games = division_games("D", teams, meetings)

    hosted = Counter((g.home, g.away) for g in games)
    for a, b in combinations(teams, 2):
        assert abs(hosted[(a, b)] - hosted[(b, a)]) <= 1

    home = Counter(g.home for g in games)
    away = Counter(g.away for g in games)
    for team in teams:
        assert abs(home[team] - away[team]) <= 1


def test_a_double_round_robin_has_each_team_host_each_opponent_once():
    teams = team_names(10)
    hosted = Counter((g.home, g.away) for g in division_games("D", teams, 2))
    assert all(hosted[(a, b)] == 1 and hosted[(b, a)] == 1 for a, b in combinations(teams, 2))


@pytest.mark.parametrize("team_count", [7, 8])
def test_a_team_plays_at_most_once_per_round(team_count):
    games = division_games("D", team_names(team_count), 2)
    by_round = defaultdict(list)
    for game in games:
        by_round[game.round].extend((game.home, game.away))
    assert all(len(teams) == len(set(teams)) for teams in by_round.values())


def test_games_are_numbered_from_the_start_index_and_carry_their_division():
    games = division_games("U12", team_names(4), 1, start_index=10)
    assert [g.index for g in games] == list(range(10, 16))
    assert {g.division for g in games} == {"U12"}


def test_a_division_needs_two_teams():
    with pytest.raises(MatchupError, match="at least 2 teams"):
        division_games("D", ["Solo"], 2)
