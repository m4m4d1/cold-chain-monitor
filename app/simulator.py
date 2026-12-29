"""Realistic simulated temperature loggers and cold-box shipments.

Every fridge and cold room has a logger that records one temperature every 10
minutes. On top of the unit's setpoint the simulator adds:

- compressor cycling (a slow wave of about ±0.5 °C);
- door openings during immunisation sessions (a short warm spike);
- power outages: frequent and long on a weak rural grid, short where a
  generator takes over. An ice-lined refrigerator (ILR) holds its temperature for
  hours, then warms quickly; when the power returns it cools down again;
- solar direct-drive fridges, which warm slowly every night and much more after
  a cloudy day, when the ice bank was not fully frozen;
- thermostat faults that push the temperature below zero (freezing);
- logger dropouts (flat battery, no signal), when no reading arrives at all.

Shipments leave on a fixed schedule from provincial to district stores and from
district stores to puskesmas, by road, sea or air, packed in cold boxes or vaccine
carriers with their own logger. Badly conditioned ice packs can freeze vaccines
in the first hours; a long delay can outlast the box's cold life.

Events are derived from a hash of (unit, hour), so the same time always gives
the same answer, whichever order readings are generated in.

    python -m app.simulator --hours 72      # fill the database with 3 days of readings
"""
import argparse
import math
import random
from datetime import datetime, timedelta, timezone
from functools import lru_cache

from . import db
from .config import (FACILITY_BY_ID, LOG_INTERVAL_MINUTES, POWER, ROUTES, UNIT_BY_ID, UNIT_TYPES,
                     UNITS)

AMBIENT = 30.0  # °C, typical daytime air temperature in a store room in eastern Indonesia
OUTAGE_LOOKBACK_H = 32
DELAYS = {"road": (0.20, 0.5, 4.0), "sea": (0.30, 4.0, 24.0), "air": (0.15, 6.0, 24.0)}  # chance, min h, max h


def _hours(ts: datetime) -> float:
    return ts.timestamp() / 3600


@lru_cache(maxsize=None)
def _outage(facility_id: str, hour: int) -> tuple | None:
    """Power outage starting in this hour at a facility: (start, length in hours)."""
    power = POWER[FACILITY_BY_ID[facility_id]["power"]]
    rng = random.Random(f"outage:{facility_id}:{hour}")
    if rng.random() < power["outage_per_hour"]:
        return hour + rng.random(), rng.choice(power["hours"])
    return None


@lru_cache(maxsize=None)
def _fault(unit_id: str, hour: int) -> tuple | None:
    """Thermostat fault starting in this hour: (start, length h, depth °C below setpoint)."""
    chance = {"cold_room": 0.0005, "ilr": 0.002, "sdd": 0.0007}[UNIT_BY_ID[unit_id]["type"]]
    rng = random.Random(f"fault:{unit_id}:{hour}")
    if rng.random() < chance:
        return hour + rng.random(), rng.uniform(2, 6), rng.uniform(5.5, 8.0)
    return None


@lru_cache(maxsize=None)
def _door(unit_id: str, hour: int) -> tuple | None:
    """Door opened in this hour: (start, length h, warm spike °C)."""
    unit = UNIT_BY_ID[unit_id]
    facility = FACILITY_BY_ID[unit["facility_id"]]
    local = (hour + facility["utc_offset"]) % 24
    chance = (0.5 if facility["level"] == "province" else 0.35) if 8 <= local < 14 else 0.02
    rng = random.Random(f"door:{unit_id}:{hour}")
    if rng.random() < chance:
        return hour + rng.random() * 0.8, rng.uniform(0.1, 0.3), rng.uniform(1.0, 4.0)
    return None


@lru_cache(maxsize=None)
def _offline(unit_id: str, hour: int) -> tuple | None:
    """Logger dropout starting in this hour: (start, length h)."""
    chance = 0.04 if UNIT_BY_ID[unit_id]["logger"] == "flaky" else 0.002
    rng = random.Random(f"offline:{unit_id}:{hour}")
    if rng.random() < chance:
        return hour + rng.random(), rng.uniform(1, 8)
    return None


@lru_cache(maxsize=None)
def _cloudy(unit_id: str, day: int) -> bool:
    return random.Random(f"cloud:{unit_id}:{day}").random() < 0.15


def outage_warming(elapsed_h: float, holdover_h: float) -> float:
    """°C above the setpoint after `elapsed_h` hours without power.

    Slow while the ice lining (or the room's thermal mass) lasts, fast after that.
    """
    if elapsed_h <= holdover_h:
        return 0.3 * elapsed_h
    return 0.3 * holdover_h + 1.6 * (elapsed_h - holdover_h)


def solar_drift(hour_of_day: float, rate: float) -> float:
    """°C above the setpoint of a solar direct-drive fridge at a local hour.

    The compressor runs on daylight only. From sunset (18:00) the cabinet warms by
    `rate` °C per hour; after sunrise (06:00) it cools back within three hours.
    """
    if hour_of_day >= 18:
        return rate * (hour_of_day - 18)
    if hour_of_day < 6:
        return rate * (hour_of_day + 6)
    return rate * 12 * max(0.0, 1 - (hour_of_day - 6) / 3)


def _power_offset(unit: dict, h: float) -> float:
    holdover = UNIT_TYPES[unit["type"]]["holdover_h"]
    warmest = 0.0
    for back in range(OUTAGE_LOOKBACK_H):
        event = _outage(unit["facility_id"], math.floor(h) - back)
        if not event or h < event[0]:
            continue
        start, length = event
        elapsed = h - start
        if elapsed <= length:
            warm = outage_warming(elapsed, holdover)
        else:
            warm = outage_warming(length, holdover) - 3.0 * (elapsed - length)  # cooling down again
        warmest = max(warmest, warm)
    return warmest


def _fault_offset(unit: dict, h: float) -> float:
    coldest = 0.0
    for back in range(9):
        event = _fault(unit["id"], math.floor(h) - back)
        if not event or h < event[0]:
            continue
        start, length, depth = event
        elapsed = h - start
        if elapsed <= length:
            off = -depth * min(1.0, elapsed / 1.5)
        else:
            off = -depth * max(0.0, 1 - (elapsed - length) / 1.5)
        coldest = min(coldest, off)
    return coldest


def _door_offset(unit: dict, h: float) -> float:
    spike = 0.0
    for back in range(2):
        event = _door(unit["id"], math.floor(h) - back)
        if event and event[0] <= h <= event[0] + event[1]:
            spike = max(spike, event[2] * (1 - (h - event[0]) / event[1]))
    return spike


def _solar_offset(unit: dict, h: float) -> float:
    local = h + FACILITY_BY_ID[unit["facility_id"]]["utc_offset"]
    day, hod = math.floor(local / 24), local % 24
    # The night after day D (evening of D and early morning of D+1) depends on D's sunshine.
    sunny_day = day if hod >= 18 else day - 1
    rate = 0.6 if _cloudy(unit["id"], sunny_day) else 0.22
    return solar_drift(hod, rate)


def logger_offline(unit: dict, h: float) -> bool:
    for back in range(9):
        event = _offline(unit["id"], math.floor(h) - back)
        if event and event[0] <= h <= event[0] + event[1]:
            return True
    return False


def reading(unit: dict, ts: datetime, rng: random.Random) -> dict | None:
    """The logger reading of one unit at `ts`, or None while the logger is offline."""
    h = _hours(ts)
    if logger_offline(unit, h):
        return None
    temp = UNIT_TYPES[unit["type"]]["setpoint"] + rng.gauss(0, 0.15)
    if unit["type"] == "sdd":
        temp += _solar_offset(unit, h)
    else:
        phase = sum(map(ord, unit["id"])) % 50
        temp += 0.5 * math.sin(2 * math.pi * (h * 60 + phase) / 50)  # compressor cycle, ~50 minutes
        temp += _power_offset(unit, h)
    temp += _door_offset(unit, h) + _fault_offset(unit, h)
    temp = max(-12.0, min(temp, AMBIENT + rng.gauss(0, 0.3)))
    return {"unit_id": unit["id"], "timestamp": ts, "temperature": round(temp, 1)}


def _align(ts: datetime, step_minutes: int) -> datetime:
    ts = ts.replace(second=0, microsecond=0)
    return ts - timedelta(minutes=ts.minute % step_minutes)


def generate(start: datetime, end: datetime, step_minutes: int = LOG_INTERVAL_MINUTES,
             seed: int | None = None) -> list[dict]:
    """Readings of every unit from `start` to `end` (logger dropouts leave gaps)."""
    rng = random.Random(seed)
    rows = []
    ts = _align(start, step_minutes)
    while ts <= end:
        for unit in UNITS:
            r = reading(unit, ts, rng)
            if r:
                rows.append(r)
        ts += timedelta(minutes=step_minutes)
    return rows


# ---- shipments -------------------------------------------------------------

def make_shipment(route: dict, departed: datetime) -> dict:
    origin = FACILITY_BY_ID[route["origin"]]
    local_date = (departed + timedelta(hours=origin["utc_offset"])).strftime("%Y%m%d")
    sid = f"shp-{route['id']}-{local_date}"
    rng = random.Random(sid)
    chance, low, high = DELAYS[route["mode"]]
    delay = rng.uniform(low, high) if rng.random() < chance else 0.0
    eta = departed + timedelta(hours=route["hours"])
    carrier = route["hours"] <= 4
    to_puskesmas = FACILITY_BY_ID[route["destination"]]["level"] == "puskesmas"
    return {
        "id": sid, "route_id": route["id"], "origin": route["origin"], "destination": route["destination"],
        "mode": route["mode"], "departed": departed, "eta": eta,
        "arrival": eta + timedelta(hours=round(delay, 2)),
        "doses": rng.randrange(40, 400, 10) if to_puskesmas else rng.randrange(800, 4000, 50),
        "box": "vaccine_carrier" if carrier else "cold_box",
        "cold_life_h": round(rng.uniform(16, 24) if carrier else rng.uniform(36, 50), 1),
        "bad_ice": int(rng.random() < 0.12),
    }


def shipments_between(start: datetime, end: datetime) -> list[dict]:
    """Every scheduled shipment that is on the road at some point between start and end."""
    out = []
    first, last = math.floor(start.timestamp() / 86400) - 4, math.floor(end.timestamp() / 86400) + 1
    for route in ROUTES:
        offset = sum(map(ord, route["id"])) % route["every_days"]
        utc_offset = FACILITY_BY_ID[route["origin"]]["utc_offset"]
        for day in range(first, last + 1):
            if (day + offset) % route["every_days"]:
                continue
            departed = datetime.fromtimestamp(day * 86400, timezone.utc) + timedelta(hours=7 - utc_offset)
            ship = make_shipment(route, departed)
            if ship["departed"] <= end and ship["arrival"] >= start:
                out.append(ship)
    return sorted(out, key=lambda s: s["departed"])


def _as_dt(value) -> datetime:
    return value if isinstance(value, datetime) else datetime.fromisoformat(value)


def box_reading(shipment: dict, ts: datetime, rng: random.Random) -> dict:
    """Temperature inside a cold box or vaccine carrier `ts` after it was packed."""
    elapsed = (ts - _as_dt(shipment["departed"])).total_seconds() / 3600
    temp = 4.5 + 0.04 * elapsed + 0.4 * math.sin(2 * math.pi * (_hours(ts) - 3) / 24)
    if shipment["bad_ice"]:
        temp -= 6.5 * max(0.0, 1 - elapsed / 3)  # ice packs straight from the freezer
    if elapsed > shipment["cold_life_h"]:
        temp += 0.45 * (elapsed - shipment["cold_life_h"])  # ice packs have melted
    temp = min(temp + rng.gauss(0, 0.12), AMBIENT + 2)
    return {"unit_id": shipment["id"], "timestamp": ts, "temperature": round(temp, 1)}


def box_readings(shipments: list[dict], start: datetime, end: datetime, rng: random.Random,
                 step_minutes: int = LOG_INTERVAL_MINUTES) -> list[dict]:
    rows = []
    for s in shipments:
        ts = _align(max(_as_dt(s["departed"]), start), step_minutes)
        stop = min(_as_dt(s["arrival"]), end)
        while ts <= stop:
            if ts >= _as_dt(s["departed"]):
                rows.append(box_reading(s, ts, rng))
            ts += timedelta(minutes=step_minutes)
    return rows


# ---- storage ---------------------------------------------------------------

def backfill(hours: int = 72, step_minutes: int = LOG_INTERVAL_MINUTES, seed: int | None = 42) -> int:
    """Store `hours` of logger history and shipments ending now. Returns the number of readings."""
    end = _align(datetime.now(timezone.utc), step_minutes)
    start = end - timedelta(hours=hours)
    rng = random.Random(seed)
    rows = generate(start, end, step_minutes, seed)
    ships = shipments_between(start, end)
    rows += box_readings(ships, start, end, rng, step_minutes)
    db.init_db()
    db.upsert_shipments(ships)
    return db.insert_readings(rows)


def tick(now: datetime, rng: random.Random) -> int:
    """Add one reading per unit and per cold box on the road (for the live server)."""
    rows = [r for r in (reading(u, now, rng) for u in UNITS) if r]
    ships = shipments_between(now - timedelta(minutes=LOG_INTERVAL_MINUTES), now)
    db.upsert_shipments(ships)
    rows += [box_reading(s, now, rng) for s in ships if s["departed"] <= now <= s["arrival"]]
    return db.insert_readings(rows)


def main() -> None:
    parser = argparse.ArgumentParser(description="Fill the database with simulated logger readings.")
    parser.add_argument("--hours", type=int, default=72)
    parser.add_argument("--step", type=int, default=LOG_INTERVAL_MINUTES, help="minutes between readings")
    args = parser.parse_args()
    n = backfill(args.hours, args.step)
    print(f"stored {n} readings and {db.count_shipments()} shipments in {db.db_path()}")


if __name__ == "__main__":
    main()
