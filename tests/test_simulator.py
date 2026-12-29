import random
from datetime import datetime, timedelta, timezone

import pytest

from app import db, simulator
from app.config import FACILITY_BY_ID, ROUTES, UNITS

END = datetime(2026, 10, 26, tzinfo=timezone.utc)


def test_generate_covers_every_unit_every_ten_minutes():
    rows = simulator.generate(END - timedelta(hours=24), END, seed=1)
    steps = 24 * 6 + 1
    assert {r["unit_id"] for r in rows} == {u["id"] for u in UNITS}
    # Logger dropouts leave gaps, but most readings arrive.
    assert 0.9 * steps * len(UNITS) <= len(rows) <= steps * len(UNITS)


def test_same_seed_gives_same_readings():
    a = simulator.generate(END - timedelta(hours=6), END, seed=7)
    b = simulator.generate(END - timedelta(hours=6), END, seed=7)
    assert a == b


def test_temperatures_stay_physically_plausible():
    for r in simulator.generate(END - timedelta(days=7), END, seed=2):
        assert -12 <= r["temperature"] <= 32


def test_fridges_are_mostly_within_two_to_eight():
    rows = simulator.generate(END - timedelta(days=3), END, seed=3)
    inside = sum(1 for r in rows if 2 <= r["temperature"] <= 8)
    assert inside / len(rows) > 0.9


@pytest.mark.parametrize("hours,in_range", [(5, True), (10, True), (14, False)])
def test_ice_lined_fridge_holds_over_then_warms(hours, in_range):
    # An ILR starts at +4.5 °C and holds its ice lining for about 10 hours.
    assert (4.5 + simulator.outage_warming(hours, 10) <= 8) is in_range


def test_solar_fridge_warms_more_after_a_cloudy_day():
    clear, cloudy = simulator.solar_drift(5.5, 0.22), simulator.solar_drift(5.5, 0.6)
    assert 3.5 + clear < 8 < 3.5 + cloudy
    assert simulator.solar_drift(12, 0.6) == 0


def test_shipments_follow_the_schedule():
    ships = simulator.shipments_between(END - timedelta(days=4), END)
    assert {s["route_id"] for s in ships} == {r["id"] for r in ROUTES}
    for s in ships:
        assert s["departed"] < s["eta"] <= s["arrival"]
        assert FACILITY_BY_ID[s["origin"]]["level"] != "puskesmas"
        assert s["id"].startswith(f"shp-{s['route_id']}-")


def test_cold_box_with_frozen_ice_packs_starts_below_zero():
    ship = {**simulator.shipments_between(END - timedelta(days=4), END)[0], "bad_ice": 1}
    rng = random.Random(1)
    first = simulator.box_reading(ship, ship["departed"], rng)
    later = simulator.box_reading(ship, ship["departed"] + timedelta(hours=4), rng)
    assert first["temperature"] < 0 < later["temperature"]


def test_backfill_stores_readings():
    n = simulator.backfill(hours=6)
    assert n == db.count() > 0.9 * 37 * len(UNITS)
    assert len(db.latest_by_unit()) >= len(UNITS) - 2


def test_backfill_stores_shipments():
    # Shipments leave once a day per route, so a short window can have none on the road;
    # every 72-hour window has some.
    simulator.backfill(hours=72)
    assert db.count_shipments() > 0
