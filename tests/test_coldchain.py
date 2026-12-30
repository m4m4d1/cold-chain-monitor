from datetime import datetime, timedelta, timezone

import pytest

from app import coldchain, config

START = datetime(2026, 10, 26, tzinfo=timezone.utc)


def series(temps, start=START, step=10, unit_id="soe-ilr1"):
    return [{"unit_id": unit_id, "timestamp": coldchain.iso(start + timedelta(minutes=i * step)), "temperature": t}
            for i, t in enumerate(temps)]


@pytest.mark.parametrize("temp,expected", [(5, "ok"), (2, "ok"), (8, "ok"), (8.1, "heat"), (1.5, "cold"),
                                           (-0.5, "freeze"), (-3, "freeze")])
def test_zone(temp, expected):
    assert coldchain.zone(temp) == expected


def test_heat_excursion_is_found_with_duration_and_peak():
    exc = coldchain.excursions(series([5, 5, 9, 9.5, 10, 9, 5]))
    assert len(exc) == 1
    assert exc[0]["kind"] == "heat" and exc[0]["minutes"] == 40 and exc[0]["peak"] == 10


def test_freeze_and_cold_are_told_apart():
    assert coldchain.excursions(series([4, -1, -0.8, 3]))[0]["kind"] == "freeze"
    assert coldchain.excursions(series([4, 1.5, 1.2, 4]))[0]["kind"] == "cold"


def test_a_long_logger_gap_splits_an_excursion():
    rows = series([9, 9]) + series([9, 9], start=START + timedelta(hours=3))
    assert len(coldchain.excursions(rows)) == 2


def test_exposure_counts_minutes():
    exp = coldchain.exposure(series([5, 9, 9, 1, -1]))
    assert exp["minutes_heat"] == 20 and exp["minutes_cold"] == 20 and exp["minutes_freeze"] == 10
    assert exp["min"] == -1 and exp["max"] == 9


def test_alerts_respect_the_excursion_limit(monkeypatch):
    now = START + timedelta(hours=1)
    target = {"unit_id": "soe-ilr1"}
    thirty = series([5, 9, 9, 9, 5])        # 30 minutes above +8 °C: not longer than the limit
    assert coldchain.alerts(target, thirty, START, now) == []
    forty = series([5, 9, 9, 9, 9, 5])
    assert [a["type"] for a in coldchain.alerts(target, forty, START, now)] == ["heat_excursion"]
    monkeypatch.setattr(config, "EXCURSION_MINUTES", 20)
    assert [a["type"] for a in coldchain.alerts(target, thirty, START, now)] == ["heat_excursion"]


def test_any_freeze_is_an_alert():
    alerts = coldchain.alerts({}, series([4, -0.6, 4]), START, START + timedelta(minutes=30))
    assert [a["type"] for a in alerts] == ["freeze"]


def test_logger_offline_alert():
    now = START + timedelta(hours=3)
    alerts = coldchain.alerts({}, series([5, 5, 5]), START, now)
    assert [a["type"] for a in alerts] == ["logger_offline"]
    assert alerts[0]["ongoing"] is True
    assert coldchain.alerts({}, [], START, now)[0]["type"] == "logger_offline"


@pytest.mark.parametrize("temps,status", [
    ([5, 5, 5, 5], "ok"),
    ([5, 5, 9, 9], "warning"),            # out of range, but only 20 minutes so far
    ([5, 9, 9, 9, 9, 9], "alarm"),        # 50 minutes above +8 °C
    ([5, 5, 5, -1], "alarm"),             # freezing now
    ([5, -1, 5, 5], "warning"),           # froze earlier today
])
def test_unit_status(temps, status):
    rows = series(temps)
    now = coldchain.parse(rows[-1]["timestamp"]) + timedelta(minutes=5)
    assert coldchain.unit_state(rows, now)["status"] == status


def test_status_offline_when_logger_is_silent():
    assert coldchain.unit_state(series([5, 5]), START + timedelta(hours=2))["status"] == "offline"
    assert coldchain.unit_state([], START)["status"] == "offline"


def test_freeze_puts_only_freeze_sensitive_vaccines_at_risk():
    stock = {"hepb": 100, "dpt_hb_hib": 200, "mr": 300, "bopv": 400}
    risk = {r["vaccine"]: r for r in coldchain.stock_at_risk(stock, series([4, -1, 4]))}
    assert set(risk) == {"hepb", "dpt_hb_hib"}
    assert risk["hepb"]["reasons"] == ["freeze"]


def test_heat_budget_depends_on_sensitivity():
    stock = {"bopv": 100, "mr": 100, "td": 100}
    two_hours = series([9] * 12)        # 120 minutes above +8 °C
    assert {r["vaccine"] for r in coldchain.stock_at_risk(stock, two_hours)} == {"bopv"}
    eleven_hours = series([9] * 66)     # 660 minutes
    assert {r["vaccine"] for r in coldchain.stock_at_risk(stock, eleven_hours)} == {"bopv", "mr"}
