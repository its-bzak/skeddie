"""Small league files for tests, built as plain dicts so each test can change one setting."""

import copy
from pathlib import Path

from engine.config import League

SAMPLE_LEAGUE = Path(__file__).resolve().parents[1] / "examples" / "sample_league.json"

SMALL = {
    "organization": {
        "name": "Test League",
        "rules": {"meetings_per_opponent": 2, "max_games_per_week": 2},
        "gyms": [{"name": "Main Gym", "courts": ["Court 1", "Court 2"]}],
    },
    "season": {
        "name": "Test Season",
        # Saturday 2026-11-28 through Sunday 2026-12-20: four weekends.
        "start_date": "2026-11-28",
        "end_date": "2026-12-20",
        "game_windows": [
            {"days": ["Sat", "Sun"], "start": "09:00", "end": "12:00", "game_length_minutes": 60, "gym": "Main Gym"},
        ],
        "divisions": [{"name": "U10", "teams": ["Hawks", "Eagles", "Owls", "Ravens"]}],
    },
}


def small_league_data() -> dict:
    """A fresh copy of SMALL to edit: 4 teams meeting twice (12 games), 48 slots."""
    return copy.deepcopy(SMALL)


def small_league() -> League:
    return League.model_validate(small_league_data())
