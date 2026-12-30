"""Temperature excursions, exposure, unit status, alerts and stock at risk.

Rules (see app/config.py for the sources; verify before official use):

- A reading is in range between +2 and +8 °C. Below +2 °C it is "cold", at or
  below -0.5 °C a "freeze" reading, above +8 °C "heat".
- An excursion is a run of consecutive out-of-range readings on the same side of
  the range. Its duration counts each reading as one logging interval (10 min).
  A logger gap longer than OFFLINE_MINUTES splits a run.
- Alerts: any freeze event (whatever its length); a heat or cold excursion longer
  than EXCURSION_MINUTES; a logger that sent nothing for more than OFFLINE_MINUTES.
- Unit status: "offline" when the last reading is older than OFFLINE_MINUTES;
  "alarm" when the unit is freezing now or the current excursion is longer than
  EXCURSION_MINUTES; "warning" when it is out of range now (shorter) or had an
  alert-worthy excursion in the last 24 hours; otherwise "ok".
- Stock at risk: freeze-sensitive vaccines in a unit with a freeze event, and
  vaccines whose heat budget (HEAT_RISK_MINUTES above +8 °C) was used up, within
  RISK_WINDOW_HOURS. Freeze-exposed vials need a shake test, heat-exposed vials a
  check of the vaccine vial monitor (VVM).
"""
from datetime import datetime, timedelta, timezone

from . import config


def parse(ts) -> datetime:
    dt = ts if isinstance(ts, datetime) else datetime.fromisoformat(ts)
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).isoformat(timespec="seconds")


def zone(temp: float) -> str:
    if temp <= config.FREEZE_LIMIT:
        return "freeze"
    if temp < config.SAFE_LOW:
        return "cold"
    if temp > config.SAFE_HIGH:
        return "heat"
    return "ok"


def _side(temp: float) -> str | None:
    if temp < config.SAFE_LOW:
        return "low"
    if temp > config.SAFE_HIGH:
        return "high"
    return None


def excursions(readings: list[dict]) -> list[dict]:
    """Runs of out-of-range readings, oldest first."""
    interval = config.LOG_INTERVAL_MINUTES
    out, run, side, prev = [], [], None, None

    def close():
        if not run:
            return
        temps = [r["temperature"] for r in run]
        start, end = parse(run[0]["timestamp"]), parse(run[-1]["timestamp"])
        if side == "high":
            kind, peak = "heat", max(temps)
            degree = sum(t - config.SAFE_HIGH for t in temps) * interval
        else:
            kind = "freeze" if min(temps) <= config.FREEZE_LIMIT else "cold"
            peak = min(temps)
            degree = sum(config.SAFE_LOW - t for t in temps) * interval
        out.append({"kind": kind, "start": iso(start), "end": iso(end),
                    "minutes": int((end - start).total_seconds() // 60) + interval,
                    "peak": peak, "degree_minutes": round(degree, 1), "readings": len(run)})

    for r in readings:
        s = _side(r["temperature"])
        ts = parse(r["timestamp"])
        gap = prev is not None and (ts - prev).total_seconds() / 60 > config.OFFLINE_MINUTES
        if run and (s != side or gap):
            close()
            run = []
        if s:
            run.append(r)
        side, prev = s, ts
    close()
    return out


def exposure(readings: list[dict]) -> dict:
    """Minutes spent above +8 °C, below +2 °C and at or below the freeze limit."""
    interval = config.LOG_INTERVAL_MINUTES
    temps = [r["temperature"] for r in readings]
    return {
        "minutes_heat": interval * sum(1 for t in temps if t > config.SAFE_HIGH),
        "minutes_cold": interval * sum(1 for t in temps if t < config.SAFE_LOW),
        "minutes_freeze": interval * sum(1 for t in temps if t <= config.FREEZE_LIMIT),
        "degree_minutes_heat": round(interval * sum(t - config.SAFE_HIGH for t in temps if t > config.SAFE_HIGH), 1),
        "min": min(temps) if temps else None,
        "max": max(temps) if temps else None,
        "mean": round(sum(temps) / len(temps), 2) if temps else None,
    }


def offline_gaps(readings: list[dict], since: datetime, now: datetime) -> list[dict]:
    """Periods longer than OFFLINE_MINUTES without a reading that end after `since`.

    A unit with no readings at all has been offline since `since`.
    """
    limit = timedelta(minutes=config.OFFLINE_MINUTES)
    edges = [parse(r["timestamp"]) for r in readings] or [since]
    edges.append(now)
    out = []
    for i in range(len(edges) - 1):
        a, b = edges[i], edges[i + 1]
        if b - a > limit and b >= since:
            ongoing = i == len(edges) - 2
            out.append({"start": iso(a), "end": None if ongoing else iso(b), "ongoing": ongoing,
                        "minutes": int((b - a).total_seconds() // 60)})
    return out


def alert_worthy(exc: dict, limit: int | None = None) -> bool:
    limit = config.EXCURSION_MINUTES if limit is None else limit
    return exc["kind"] == "freeze" or exc["minutes"] > limit


def unit_state(readings: list[dict], now: datetime) -> dict:
    """Latest reading, current excursion and status of one unit or cold box."""
    if not readings:
        return {"latest": None, "status": "offline", "current_excursion": None}
    latest = readings[-1]
    latest_ts = parse(latest["timestamp"])
    excs = excursions(readings)
    current = excs[-1] if excs and excs[-1]["end"] == iso(latest_ts) else None
    day_ago = iso(now - timedelta(hours=24))
    if now - latest_ts > timedelta(minutes=config.OFFLINE_MINUTES):
        status = "offline"
    elif current and alert_worthy(current):
        status = "alarm"
    elif current or any(alert_worthy(e) and e["end"] >= day_ago for e in excs):
        status = "warning"
    else:
        status = "ok"
    return {"latest": {"timestamp": latest["timestamp"], "temperature": latest["temperature"],
                       "zone": zone(latest["temperature"])},
            "status": status, "current_excursion": current}


def worst(statuses: list[str]) -> str:
    return max(statuses, key=config.STATUS_ORDER.index, default="offline")


def stock_at_risk(stock: dict[str, int], readings: list[dict]) -> list[dict]:
    """Vaccines in a unit that may have been damaged within the readings given."""
    froze = any(e["kind"] == "freeze" for e in excursions(readings))
    heat_minutes = exposure(readings)["minutes_heat"]
    out = []
    for vaccine, doses in stock.items():
        spec = config.VACCINES[vaccine]
        reasons = []
        if froze and spec["freeze_sensitive"]:
            reasons.append("freeze")
        if heat_minutes >= config.HEAT_RISK_MINUTES[spec["heat"]]:
            reasons.append("heat")
        if reasons and doses:
            out.append({"vaccine": vaccine, "doses": doses, "reasons": reasons})
    return out


def alerts(target: dict, readings: list[dict], since: datetime, now: datetime,
           check_offline: bool = True) -> list[dict]:
    """Alerts for one unit or cold box. `target` holds the ids to attach to each alert."""
    out = []
    since_iso = iso(since)
    excs = excursions(readings)
    last_iso = readings[-1]["timestamp"] if readings else None
    for e in excs:
        if not alert_worthy(e) or e["end"] < since_iso:
            continue
        kind = {"freeze": "freeze", "heat": "heat_excursion", "cold": "cold_excursion"}[e["kind"]]
        ongoing = e["end"] == (iso(parse(last_iso)) if last_iso else None) and \
            now - parse(e["end"]) <= timedelta(minutes=config.OFFLINE_MINUTES)
        out.append({**target, "type": kind, "label": config.ALERT_TYPES[kind], "start": e["start"],
                    "end": None if ongoing else e["end"], "ongoing": ongoing, "minutes": e["minutes"],
                    "peak": e["peak"]})
    if check_offline:
        for g in offline_gaps(readings, since, now):
            out.append({**target, "type": "logger_offline", "label": config.ALERT_TYPES["logger_offline"],
                        "start": g["start"], "end": g["end"], "ongoing": g["ongoing"], "minutes": g["minutes"],
                        "peak": None})
    return out
