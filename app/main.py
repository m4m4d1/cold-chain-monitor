"""REST API (and, once the web/ folder exists, the dashboard).

    uvicorn app.main:app --reload      # then open http://localhost:8000 and /docs

Environment variables:
    CC_DB                       SQLite file (default data/coldchain.db)
    CC_SIMULATE                 1 (default) to add simulated readings every CC_SIM_INTERVAL seconds
    CC_SIM_INTERVAL             seconds between simulated readings (default 600, the logging interval)
    CC_API_KEY                  if set, POST /api/readings requires the header X-API-Key
    CC_EXCURSION_MINUTES        heat or cold excursion length that raises an alert (default 30)
    CC_LOGGER_OFFLINE_MINUTES   silence after which a logger counts as offline (default 60)
"""
import asyncio
import os
import random
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi import FastAPI, Header, HTTPException, Query
from fastapi.staticfiles import StaticFiles

from . import __version__, coldchain, config, db, simulator
from .config import (ALERT_TYPES, FACILITIES, FACILITY_BY_ID, LEVELS, MODES, ROUTE_BY_ID, STATUSES,
                     UNIT_BY_ID, UNIT_TYPES, UNITS, VACCINES)
from .models import SHIPMENT_ID, ReadingIn

WEB_DIR = Path(__file__).resolve().parent.parent / "web"


async def simulate_forever(interval: int) -> None:
    rng = random.Random()
    while True:
        await asyncio.sleep(interval)
        simulator.tick(datetime.now(timezone.utc), rng)


@asynccontextmanager
async def lifespan(app: FastAPI):
    db.init_db()
    task = None
    if os.environ.get("CC_SIMULATE", "1") == "1":
        if db.count() == 0:
            simulator.backfill(hours=config.RISK_WINDOW_HOURS)
        task = asyncio.create_task(simulate_forever(int(os.environ.get("CC_SIM_INTERVAL", "600"))))
    yield
    if task:
        task.cancel()


app = FastAPI(
    title="Vaccine Cold-Chain Monitor",
    description="Vaccine fridges, cold rooms and cold boxes in Indonesia's 3T regions: temperature "
                "excursions, freeze events, shipments and stock at risk.",
    version=__version__,
    lifespan=lifespan,
)


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


# ---- views ------------------------------------------------------------------

def unit_view(unit: dict, readings: list[dict], now: datetime) -> dict:
    day_ago = coldchain.iso(now - timedelta(hours=24))
    stock = config.unit_stock(unit["id"])
    risk = coldchain.stock_at_risk(stock, readings)
    return {
        **unit, "type_label": {"en": UNIT_TYPES[unit["type"]]["en"], "id": UNIT_TYPES[unit["type"]]["id"]},
        **coldchain.unit_state(readings, now),
        "exposure_24h": coldchain.exposure([r for r in readings if r["timestamp"] >= day_ago]),
        "doses": sum(stock.values()), "doses_at_risk": sum(r["doses"] for r in risk),
        "stock": stock, "stock_at_risk": risk,
    }


def facility_view(facility: dict, history: dict[str, list[dict]], now: datetime) -> dict:
    units = [unit_view(u, history.get(u["id"], []), now) for u in UNITS if u["facility_id"] == facility["id"]]
    at_risk: dict[str, dict] = {}
    for u in units:
        for r in u["stock_at_risk"]:
            entry = at_risk.setdefault(r["vaccine"], {"vaccine": r["vaccine"], "doses": 0, "reasons": []})
            entry["doses"] += r["doses"]
            entry["reasons"] = sorted(set(entry["reasons"]) | set(r["reasons"]))
    temps = [u["latest"]["temperature"] for u in units if u["latest"] and u["status"] != "offline"]
    return {
        **facility, "level_label": LEVELS[facility["level"]],
        "status": coldchain.worst([u["status"] for u in units]),
        "units": units, "temp_min": min(temps, default=None), "temp_max": max(temps, default=None),
        "doses": sum(u["doses"] for u in units), "doses_at_risk": sum(u["doses_at_risk"] for u in units),
        "stock_at_risk": sorted(at_risk.values(), key=lambda r: -r["doses"]),
    }


def _point(f: dict) -> list[float]:
    return [f["lat"], f["lon"]]


def along(path: list[list[float]], fraction: float) -> list[float]:
    """The point a `fraction` of the way along a polyline."""
    legs = [((b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2) ** 0.5 for a, b in zip(path, path[1:])]
    target = max(0.0, min(1.0, fraction)) * sum(legs)
    for (a, b), length in zip(zip(path, path[1:]), legs):
        if target <= length and length:
            k = target / length
            return [round(a[0] + (b[0] - a[0]) * k, 4), round(a[1] + (b[1] - a[1]) * k, 4)]
        target -= length
    return path[-1]


def shipment_view(s: dict, readings: list[dict], now: datetime) -> dict:
    departed, eta, arrival = (coldchain.parse(s[k]) for k in ("departed", "eta", "arrival"))
    if now < departed:
        status, progress = "planned", 0.0
    elif now >= arrival:
        status, progress = "delivered", 1.0
    else:
        status = "delayed" if now > eta else "in_transit"
        progress = min(0.97, (now - departed) / (eta - departed))
    origin, dest = FACILITY_BY_ID[s["origin"]], FACILITY_BY_ID[s["destination"]]
    path = [_point(origin)] + ROUTE_BY_ID[s["route_id"]]["via"] + [_point(dest)]
    excs = coldchain.excursions(readings)
    exp = coldchain.exposure(readings)
    condition = ("alarm" if any(coldchain.alert_worthy(e) for e in excs) else "warning" if excs else "ok")
    return {
        "id": s["id"], "route_id": s["route_id"], "mode": s["mode"], "mode_label": MODES[s["mode"]],
        "origin": {"id": origin["id"], "name": origin["name"], "town": origin["town"]},
        "destination": {"id": dest["id"], "name": dest["name"], "town": dest["town"]},
        "departed": s["departed"], "eta": s["eta"], "arrived": s["arrival"] if status == "delivered" else None,
        "status": status, "progress": round(progress, 3), "position": along(path, progress), "path": path,
        "doses": s["doses"], "box": s["box"], "condition": condition,
        "latest": readings[-1] if readings else None, "temp_min": exp["min"], "temp_max": exp["max"],
        "minutes_heat": exp["minutes_heat"], "minutes_freeze": exp["minutes_freeze"],
        "excursions": [{k: e[k] for k in ("kind", "start", "minutes", "peak")} for e in excs],
    }


def snapshot(now: datetime) -> tuple[list[dict], list[dict], dict]:
    history = db.history_by_unit(config.RISK_WINDOW_HOURS)
    facilities = [facility_view(f, history, now) for f in FACILITIES]
    ships = [shipment_view(s, history.get(s["id"], []), now)
             for s in db.shipments(since=now - timedelta(hours=config.RISK_WINDOW_HOURS))]
    return facilities, [s for s in ships if s["status"] != "planned"], history


def collect_alerts(history: dict[str, list[dict]], hours: int, now: datetime) -> list[dict]:
    since = now - timedelta(hours=hours)
    out = []
    for u in UNITS:
        target = {"unit_id": u["id"], "facility_id": u["facility_id"], "shipment_id": None}
        out += coldchain.alerts(target, history.get(u["id"], []), since, now)
    for s in db.shipments(since=since):
        target = {"unit_id": None, "facility_id": s["destination"], "shipment_id": s["id"]}
        out += coldchain.alerts(target, history.get(s["id"], []), since, now, check_offline=False)
    return sorted(out, key=lambda a: a["start"], reverse=True)


# ---- endpoints --------------------------------------------------------------

@app.get("/api/health")
def health() -> dict:
    return {"status": "ok", "version": __version__, "readings": db.count(), "shipments": db.count_shipments()}


@app.get("/api/meta")
def meta() -> dict:
    """Limits, vaccines, equipment and labels, for building a UI."""
    return {
        "limits": {"safe_low": config.SAFE_LOW, "safe_high": config.SAFE_HIGH, "freeze_limit": config.FREEZE_LIMIT,
                   "excursion_minutes": config.EXCURSION_MINUTES, "offline_minutes": config.OFFLINE_MINUTES,
                   "log_interval_minutes": config.LOG_INTERVAL_MINUTES,
                   "risk_window_hours": config.RISK_WINDOW_HOURS, "heat_risk_minutes": config.HEAT_RISK_MINUTES},
        "vaccines": VACCINES, "unit_types": UNIT_TYPES, "levels": LEVELS, "modes": MODES,
        "statuses": STATUSES, "alert_types": ALERT_TYPES,
    }


@app.get("/api/facilities")
def facilities() -> list[dict]:
    return snapshot(now_utc())[0]


@app.get("/api/facilities/{facility_id}")
def facility(facility_id: str) -> dict:
    if facility_id not in FACILITY_BY_ID:
        raise HTTPException(404, f"unknown facility '{facility_id}'")
    history = db.history_by_unit(config.RISK_WINDOW_HOURS)
    view = facility_view(FACILITY_BY_ID[facility_id], history, now_utc())
    for u in view["units"]:
        u["excursions"] = coldchain.excursions(history.get(u["id"], []))
    return view


def downsample(rows: list[dict], step: int) -> list[dict]:
    """Keep one reading per `step` minutes: the one furthest from the middle of the range."""
    if step <= config.LOG_INTERVAL_MINUTES:
        return rows
    mid = (config.SAFE_LOW + config.SAFE_HIGH) / 2
    buckets: dict[int, dict] = {}
    for r in rows:
        key = int(coldchain.parse(r["timestamp"]).timestamp() // (step * 60))
        if key not in buckets or abs(r["temperature"] - mid) > abs(buckets[key]["temperature"] - mid):
            buckets[key] = r
    return list(buckets.values())


def readings_out(rows: list[dict], step: int) -> list[dict]:
    return [{"timestamp": r["timestamp"], "temperature": r["temperature"], "zone": coldchain.zone(r["temperature"])}
            for r in downsample(rows, step)]


@app.get("/api/units/{unit_id}/readings")
def unit_readings(unit_id: str, hours: int = Query(72, ge=1, le=24 * 30),
                  step: int = Query(10, ge=1, le=360, description="minutes per point")) -> list[dict]:
    if unit_id not in UNIT_BY_ID:
        raise HTTPException(404, f"unknown unit '{unit_id}'")
    return readings_out(db.history(unit_id, hours), step)


@app.get("/api/shipments")
def shipments(hours: int = Query(72, ge=1, le=24 * 30)) -> list[dict]:
    """Shipments on the road now or delivered within the last `hours`, newest first."""
    now = now_utc()
    history = db.history_by_unit(max(hours, config.RISK_WINDOW_HOURS))
    ships = [shipment_view(s, history.get(s["id"], []), now) for s in db.shipments(since=now - timedelta(hours=hours))]
    return sorted([s for s in ships if s["status"] != "planned"], key=lambda s: s["departed"], reverse=True)


@app.get("/api/shipments/{shipment_id}/readings")
def shipment_readings(shipment_id: str, step: int = Query(10, ge=1, le=360)) -> list[dict]:
    if not db.shipment(shipment_id):
        raise HTTPException(404, f"unknown shipment '{shipment_id}'")
    return readings_out(db.history(shipment_id, hours=24 * 30), step)


@app.get("/api/summary")
def summary() -> dict:
    now = now_utc()
    facilities_, ships, history = snapshot(now)
    units = [u for f in facilities_ for u in f["units"]]
    counts = {s["key"]: 0 for s in STATUSES}
    for u in units:
        counts[u["status"]] += 1
    order = config.STATUS_ORDER
    worst = max(facilities_, key=lambda f: (order.index(f["status"]), f["doses_at_risk"]), default=None)
    return {
        "facilities": len(facilities_),
        "units": len(units),
        "reporting": len(units) - counts["offline"],
        "status_counts": counts,
        "doses": sum(f["doses"] for f in facilities_),
        "doses_at_risk": sum(f["doses_at_risk"] for f in facilities_),
        "shipments_in_transit": sum(1 for s in ships if s["status"] in {"in_transit", "delayed"}),
        "shipments_delayed": sum(1 for s in ships if s["status"] == "delayed"),
        "worst": {"facility_id": worst["id"], "status": worst["status"]} if worst else None,
        "alerts_24h": len(collect_alerts(history, 24, now)),
    }


@app.get("/api/alerts")
def alerts(hours: int = Query(24, ge=1, le=config.RISK_WINDOW_HOURS),
           kind: str | None = Query(None, alias="type",
                                    pattern="^(heat_excursion|cold_excursion|freeze|logger_offline)$")) -> list[dict]:
    now = now_utc()
    found = collect_alerts(db.history_by_unit(config.RISK_WINDOW_HOURS), hours, now)
    return [a for a in found if kind is None or a["type"] == kind][:200]


@app.post("/api/readings", status_code=201)
def ingest(reading: ReadingIn, x_api_key: str | None = Header(None)) -> dict:
    """Store a temperature from a fridge logger (or a cold box, by shipment id) and return the unit status."""
    key = os.environ.get("CC_API_KEY")
    if key and x_api_key != key:
        raise HTTPException(401, "invalid or missing X-API-Key")
    if SHIPMENT_ID.match(reading.unit_id) and not db.shipment(reading.unit_id):
        raise HTTPException(422, f"unknown shipment '{reading.unit_id}'")
    row = reading.model_dump()
    row["timestamp"] = row["timestamp"] or now_utc()
    db.insert_readings([row])
    state = coldchain.unit_state(db.history(reading.unit_id, config.RISK_WINDOW_HOURS), now_utc())
    return {"unit_id": row["unit_id"], "timestamp": db.to_iso(row["timestamp"]), "temperature": row["temperature"],
            "zone": coldchain.zone(row["temperature"]), "status": state["status"],
            "current_excursion": state["current_excursion"]}


if WEB_DIR.exists():
    app.mount("/", StaticFiles(directory=WEB_DIR, html=True), name="web")
