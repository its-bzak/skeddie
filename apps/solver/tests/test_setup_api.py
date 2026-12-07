"""Setup API: what the frontend reads and the scheduler options admins set (docs/MVP.md, Milestone 1)."""

import re
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from auth import get_token_verifier
from database import get_db
from main import app
from models import Division, Organization, Season, SlotRule

RILEY = "riley@riversideyouth.example.com"  # admin of Riverside Youth Basketball (seed data)
DAN = "dan@dansorg.example.com"  # admin of Dan's Organization


@pytest.fixture
def client(db, token_verifier, issue_token):
    """API client on the test transaction, signed in as Riley."""
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_token_verifier] = lambda: token_verifier
    try:
        yield TestClient(app, headers={"Authorization": f"Bearer {issue_token(RILEY)}"})
    finally:
        app.dependency_overrides.clear()


@pytest.fixture
def riverside(db):
    org = db.scalar(select(Organization).where(Organization.name == "Riverside Youth Basketball"))
    season = db.scalar(select(Season).where(Season.organization_id == org.id))
    return org, season, f"/orgs/{org.id}", f"/orgs/{org.id}/seasons/{season.id}"


def dans_season(db) -> Season:
    return db.scalar(select(Season).join(Organization).where(Organization.name == "Dan's Organization"))


def court_ids(client, season_url) -> dict[str, str]:
    return {f["name"]: f["id"] for f in client.get(f"{season_url}/setup").json()["fields"]}


def test_me_lists_only_the_organizations_you_administer(client, issue_token):
    me = client.get("/me").json()
    assert (me["email"], me["first_name"]) == (RILEY, "Riley")
    assert [(o["name"], o["timezone"]) for o in me["organizations"]] == [
        ("Riverside Youth Basketball", "America/New_York")
    ]

    dan = client.get("/me", headers={"Authorization": f"Bearer {issue_token(DAN)}"}).json()
    assert [o["name"] for o in dan["organizations"]] == ["Dan's Organization"]


def test_setup_shows_the_season_and_its_scheduler_options(client, riverside):
    org, season, org_url, season_url = riverside
    assert [s["name"] for s in client.get(f"{org_url}/seasons").json()] == ["Spring 2027"]

    setup = client.get(f"{season_url}/setup").json()
    assert setup["season"]["sport"] == "Basketball"
    assert [(d["name"], len(d["teams"]), d["meetings_per_opponent"], d["planned_games_per_team"])
            for d in setup["divisions"]] == [("U10", 8, 2, 14), ("U12", 10, 2, 18), ("U14", 12, 2, 22),
                                              ("U16", 12, 2, 22)]
    assert [(f["name"], f["venue_name"]) for f in setup["fields"]] == [
        ("Court 1", "Riverside Recreation Center"),
        ("Court 2", "Riverside Recreation Center"),
        ("Court 3", "Riverside Recreation Center"),
    ]
    rules = setup["slot_rules"]
    assert len(rules) == 10 and sum(r["is_fallback"] for r in rules) == 4
    assert (setup["planned_games"], setup["default_time_limit_seconds"]) == (410, 360)
    assert (setup["slots"], setup["fallback_slots"], setup["days_off"]) == (0, 0, [])

    client.post(f"{season_url}/slots/generate")
    setup = client.get(f"{season_url}/setup").json()
    assert (setup["slots"], setup["fallback_slots"]) == (442, 52)

    slots = client.get(f"{season_url}/slots").json()
    assert len(slots) == 442 and sum(s["is_fallback"] for s in slots) == 52
    assert all(s["event_id"] is None for s in slots)
    assert [s["start_time"] for s in slots] == sorted(s["start_time"] for s in slots)


def test_division_rules_are_replaced_and_name_exactly_one_game_count(client, db, riverside):
    org, season, org_url, season_url = riverside
    u10 = client.get(f"{season_url}/setup").json()["divisions"][0]
    url = f"{org_url}/divisions/{u10['id']}/rules"

    changed = client.put(url, json={"games_per_team": 10, "max_games_per_week": 1})
    assert changed.status_code == 200, changed.json()
    assert (changed.json()["meetings_per_opponent"], changed.json()["planned_games_per_team"]) == (None, 10)
    division = db.get(Division, uuid.UUID(u10["id"]))
    db.refresh(division)
    assert (division.games_per_team, division.max_games_per_week, division.allow_back_to_back_days) == (
        10, 1, False
    )

    for body in ({"games_per_team": 10, "meetings_per_opponent": 2}, {"max_games_per_week": 2}):
        response = client.put(url, json=body)
        assert response.status_code == 422
        assert "Set either" in response.json()["detail"][0]["msg"]

    # Another organization's division is invisible through Riverside's URL
    dans_division = db.scalar(select(Division).where(Division.season_id == dans_season(db).id))
    missing = client.put(f"{org_url}/divisions/{dans_division.id}/rules", json={"meetings_per_opponent": 1})
    assert missing.status_code == 404


def test_game_times_are_added_per_field_and_day(client, riverside):
    org, season, org_url, season_url = riverside
    courts = court_ids(client, season_url)
    assert client.post(f"{season_url}/slots/generate").json()["created"] == 442

    added = client.post(f"{season_url}/slot-rules", json={
        "field_ids": [courts["Court 1"], courts["Court 2"]],
        "days_of_week": [4],
        "start_time": "18:00",
        "end_time": "21:00",
        "game_length_minutes": 90,
        "is_fallback": True,
    })
    assert added.status_code == 201, added.json()
    assert [(r["day_of_week"], r["game_length_minutes"], r["is_fallback"]) for r in added.json()] == [
        (4, 90, True), (4, 90, True)
    ]

    # 13 Fridays x 2 courts x 2 games (18:00 and 19:30)
    regenerated = client.post(f"{season_url}/slots/generate").json()
    assert (regenerated["created"], regenerated["already_present"]) == (52, 442)


def test_game_times_that_overlap_or_do_not_fit_are_refused(client, db, riverside):
    org, season, org_url, season_url = riverside
    courts = court_ids(client, season_url)
    window = {"field_ids": [courts["Court 1"]], "days_of_week": [5], "start_time": "10:00", "end_time": "12:00",
              "game_length_minutes": 60}

    overlap = client.post(f"{season_url}/slot-rules", json=window)
    assert overlap.status_code == 409
    assert overlap.json()["detail"] == "These game times overlap ones already set: Court 1 on Saturday 09:00-19:00"

    backwards = client.post(f"{season_url}/slot-rules", json=window | {"days_of_week": [0], "end_time": "09:00"})
    assert backwards.status_code == 422 and "end after it starts" in backwards.json()["detail"][0]["msg"]
    too_short = client.post(f"{season_url}/slot-rules", json=window | {"days_of_week": [0],
                                                                         "game_length_minutes": 180})
    assert too_short.status_code == 422 and "shorter than one game" in too_short.json()["detail"][0]["msg"]

    dans_rule = db.scalar(select(SlotRule).where(SlotRule.season_id == dans_season(db).id))
    foreign = client.post(f"{season_url}/slot-rules", json=window | {"days_of_week": [0],
                                                                       "field_ids": [str(dans_rule.field_id)]})
    assert (foreign.status_code, foreign.json()["detail"]) == (422, "One of the chosen fields doesn't exist")
    assert client.delete(f"{org_url}/slot-rules/{dans_rule.id}").status_code == 404


def test_deleted_game_times_lose_their_free_slots_at_the_next_generation(client, riverside):
    org, season, org_url, season_url = riverside
    client.post(f"{season_url}/slots/generate")
    tuesday = next(r for r in client.get(f"{season_url}/setup").json()["slot_rules"] if r["day_of_week"] == 1)

    assert client.delete(f"{org_url}/slot-rules/{tuesday['id']}").status_code == 204
    assert client.delete(f"{org_url}/slot-rules/{tuesday['id']}").status_code == 404
    assert client.post(f"{season_url}/slots/generate").json()["removed"] == 13
    assert len(client.get(f"{season_url}/setup").json()["slot_rules"]) == 9


def test_days_off_close_every_field_until_removed(client, riverside):
    org, season, org_url, season_url = riverside
    client.post(f"{season_url}/slots/generate")

    # Memorial Day weekend: Saturday and Sunday lose 15 slots each
    added = client.post(f"{org_url}/days-off", json={"start_date": "2027-05-29", "end_date": "2027-05-31",
                                                       "reason": " Memorial Day "})
    assert added.status_code == 201, added.json()
    day_off = added.json()
    assert (day_off["end_date"], day_off["reason"]) == ("2027-05-31", "Memorial Day")
    assert client.get(f"{season_url}/setup").json()["days_off"] == [day_off]

    blocked = client.post(f"{season_url}/slots/generate").json()
    assert (blocked["removed"], blocked["blacked_out"]) == (30, 30)

    assert client.delete(f"{org_url}/days-off/{day_off['id']}").status_code == 204
    assert client.post(f"{season_url}/slots/generate").json()["created"] == 30

    backwards = client.post(f"{org_url}/days-off", json={"start_date": "2027-05-31", "end_date": "2027-05-29"})
    assert backwards.status_code == 422


def test_admins_of_other_organizations_are_refused(client, riverside, issue_token):
    org, season, org_url, season_url = riverside
    dan = {"Authorization": f"Bearer {issue_token(DAN)}"}
    for method, url in [
        ("GET", f"{org_url}/seasons"),
        ("GET", f"{season_url}/setup"),
        ("GET", f"{season_url}/slots"),
        ("POST", f"{org_url}/days-off"),
        ("DELETE", f"{org_url}/slot-rules/{uuid.uuid4()}"),
    ]:
        assert client.request(method, url, headers=dan, json={}).status_code == 403, (method, url)


def test_every_route_except_health_requires_sign_in(db, token_verifier):
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_token_verifier] = lambda: token_verifier
    anonymous = TestClient(app)
    try:
        # The OpenAPI schema is the public list of every route the API serves.
        routes = [
            (method.upper(), path)
            for path, operations in app.openapi()["paths"].items()
            if path != "/health"
            for method in operations
        ]
        assert len(routes) >= 16
        for method, path in routes:
            url = re.sub(r"\{[^}]+\}", str(uuid.uuid4()), path)
            assert anonymous.request(method, url, json={}).status_code == 401, (method, path)
    finally:
        app.dependency_overrides.clear()
