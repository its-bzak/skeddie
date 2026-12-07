import json

from engine.__main__ import main
from tests.leagues import small_league_data


def write_league(tmp_path, data) -> str:
    path = tmp_path / "league.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return str(path)


def test_prints_the_schedule_by_date(tmp_path, capsys):
    assert main([write_league(tmp_path, small_league_data())]) == 0
    out = capsys.readouterr().out
    assert out.startswith("Test League: Test Season\n12 games for 4 teams in 1 divisions")
    assert out.count(" vs ") == 12
    assert "Sat 2026-11-28" in out or "Sun 2026-11-29" in out


def test_an_invalid_file_explains_each_problem(tmp_path, capsys):
    data = small_league_data()
    data["season"]["blackouts"] = []
    data["season"]["end_date"] = "2026-01-01"
    assert main([write_league(tmp_path, data)]) == 2
    err = capsys.readouterr().err
    assert "season > blackouts: Extra inputs are not permitted" in err


def test_a_missing_file_is_reported(tmp_path, capsys):
    assert main([str(tmp_path / "missing.json")]) == 2
    assert "Could not read" in capsys.readouterr().err


def test_malformed_json_is_reported(tmp_path, capsys):
    path = tmp_path / "league.json"
    path.write_text("{ not json", encoding="utf-8")
    assert main([str(path)]) == 2
    assert "is not valid JSON" in capsys.readouterr().err


def test_a_league_that_cannot_be_scheduled_exits_1_with_reasons(tmp_path, capsys):
    data = small_league_data()
    data["organization"]["rules"]["max_games_per_week"] = 1
    assert main([write_league(tmp_path, data)]) == 1
    err = capsys.readouterr().err
    assert "Could not schedule Test Season:" in err
    assert "each team plays 6 games, but at 1 per week" in err
