from fastapi.testclient import TestClient

from app import simulator
from app.config import FACILITIES, UNITS
from app.main import app

STATUSES = {"ok", "warning", "offline", "alarm"}


def client() -> TestClient:
    simulator.backfill(hours=24)
    return TestClient(app)


def test_health():
    with client() as c:
        body = c.get("/api/health").json()
        assert body["status"] == "ok"
        assert body["readings"] > 0.9 * 145 * len(UNITS)
        assert body["shipments"] > 0


def test_facilities_have_units_status_and_stock():
    with client() as c:
        facilities = c.get("/api/facilities").json()
        assert len(facilities) == len(FACILITIES)
        assert sum(len(f["units"]) for f in facilities) == len(UNITS)
        for f in facilities:
            assert f["status"] in STATUSES
            assert f["doses"] > 0 and 0 <= f["doses_at_risk"] <= f["doses"]
            assert all(u["status"] in STATUSES for u in f["units"])


def test_facility_detail_and_unknown_facility():
    with client() as c:
        body = c.get("/api/facilities/soe").json()
        assert len(body["units"]) == 2
        assert all("excursions" in u for u in body["units"])
        assert c.get("/api/facilities/nowhere").status_code == 404


def test_unit_readings_and_downsampling():
    with client() as c:
        full = c.get("/api/units/kupang-cr1/readings?hours=12").json()
        assert 60 <= len(full) <= 73
        half_hourly = c.get("/api/units/kupang-cr1/readings?hours=12&step=30").json()
        assert 20 <= len(half_hourly) <= 25
        assert {r["zone"] for r in full} <= {"ok", "cold", "freeze", "heat"}
        assert c.get("/api/units/nowhere/readings").status_code == 404


def test_shipments_have_position_and_status():
    with client() as c:
        ships = c.get("/api/shipments").json()
        assert ships
        for s in ships:
            assert s["status"] in {"in_transit", "delayed", "delivered"}
            assert 0 <= s["progress"] <= 1 and len(s["position"]) == 2
            assert s["condition"] in {"ok", "warning", "alarm"}
        readings = c.get(f"/api/shipments/{ships[-1]['id']}/readings").json()
        assert readings and "temperature" in readings[0]
        assert c.get("/api/shipments/shp-nowhere-nowhere-20260101/readings").status_code == 404


def test_summary_counts_every_unit():
    with client() as c:
        body = c.get("/api/summary").json()
        assert body["units"] == len(UNITS)
        assert sum(body["status_counts"].values()) == len(UNITS)
        assert body["worst"]["facility_id"] in {f["id"] for f in FACILITIES}


def test_alerts_endpoint():
    with client() as c:
        alerts = c.get("/api/alerts?hours=24").json()
        assert all(a["type"] in {"heat_excursion", "cold_excursion", "freeze", "logger_offline"} for a in alerts)
        freezes = c.get("/api/alerts?hours=24&type=freeze").json()
        assert all(a["type"] == "freeze" for a in freezes)
        assert c.get("/api/alerts?type=bogus").status_code == 422
