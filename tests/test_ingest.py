from fastapi.testclient import TestClient

from app import simulator
from app.main import app

GOOD = {"unit_id": "tehoru-sdd1", "temperature": 4.6}


def test_ingest_stores_a_reading_and_returns_the_status():
    with TestClient(app) as c:
        res = c.post("/api/readings", json=GOOD)
        assert res.status_code == 201
        body = res.json()
        assert body["zone"] == "ok" and body["status"] == "ok"
        tehoru = c.get("/api/facilities/tehoru").json()
        assert tehoru["units"][0]["latest"]["temperature"] == 4.6


def test_ingest_flags_a_freeze_event():
    with TestClient(app) as c:
        body = c.post("/api/readings", json={**GOOD, "temperature": -1.5}).json()
        assert body["zone"] == "freeze" and body["status"] == "alarm"
        alerts = c.get("/api/alerts?hours=1&type=freeze").json()
        assert [a["unit_id"] for a in alerts] == ["tehoru-sdd1"]


def test_ingest_accepts_cold_box_readings_for_known_shipments():
    simulator.backfill(hours=72)  # a shorter window can have no shipment on the road
    with TestClient(app) as c:
        ship = c.get("/api/shipments").json()[0]["id"]
        assert c.post("/api/readings", json={"unit_id": ship, "temperature": 5.1}).status_code == 201
        unknown = {"unit_id": "shp-kupang-soe-19990101", "temperature": 5.1}
        assert c.post("/api/readings", json=unknown).status_code == 422


def test_ingest_validates_input():
    with TestClient(app) as c:
        assert c.post("/api/readings", json={**GOOD, "unit_id": "nowhere"}).status_code == 422
        assert c.post("/api/readings", json={**GOOD, "temperature": 99}).status_code == 422
        assert c.post("/api/readings", json={"unit_id": "tehoru-sdd1"}).status_code == 422


def test_api_key_is_enforced_when_set(monkeypatch):
    monkeypatch.setenv("CC_API_KEY", "secret")
    with TestClient(app) as c:
        assert c.post("/api/readings", json=GOOD).status_code == 401
        assert c.post("/api/readings", json=GOOD, headers={"X-API-Key": "secret"}).status_code == 201
