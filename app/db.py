"""SQLite storage for logger readings and shipments (standard library only)."""
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import config

COLUMNS = ["unit_id", "timestamp", "temperature"]
SHIPMENT_COLUMNS = ["id", "route_id", "origin", "destination", "mode", "departed", "eta", "arrival",
                    "doses", "box", "cold_life_h", "bad_ice"]

SCHEMA = """
CREATE TABLE IF NOT EXISTS readings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    unit_id TEXT NOT NULL,
    timestamp TEXT NOT NULL,
    temperature REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_readings_unit_time ON readings (unit_id, timestamp);
CREATE INDEX IF NOT EXISTS idx_readings_time ON readings (timestamp);
CREATE TABLE IF NOT EXISTS shipments (
    id TEXT PRIMARY KEY,
    route_id TEXT NOT NULL,
    origin TEXT NOT NULL,
    destination TEXT NOT NULL,
    mode TEXT NOT NULL,
    departed TEXT NOT NULL,
    eta TEXT NOT NULL,
    arrival TEXT NOT NULL,
    doses INTEGER NOT NULL,
    box TEXT NOT NULL,
    cold_life_h REAL NOT NULL,
    bad_ice INTEGER NOT NULL
);
"""


def db_path() -> Path:
    return config.DB_PATH


@contextmanager
def connect():
    path = db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db() -> None:
    with connect() as conn:
        conn.executescript(SCHEMA)


def to_iso(ts: datetime | str) -> str:
    if isinstance(ts, str):
        ts = datetime.fromisoformat(ts)
    if ts.tzinfo is None:
        ts = ts.replace(tzinfo=timezone.utc)
    return ts.astimezone(timezone.utc).isoformat(timespec="seconds")


def insert_readings(rows: list[dict]) -> int:
    data = [(r["unit_id"], to_iso(r["timestamp"]), r["temperature"]) for r in rows]
    with connect() as conn:
        conn.executemany("INSERT INTO readings (unit_id, timestamp, temperature) VALUES (?, ?, ?)", data)
    return len(data)


def upsert_shipments(rows: list[dict]) -> int:
    data = [tuple(to_iso(r[c]) if c in {"departed", "eta", "arrival"} else r[c] for c in SHIPMENT_COLUMNS)
            for r in rows]
    with connect() as conn:
        conn.executemany(
            f"INSERT OR REPLACE INTO shipments ({', '.join(SHIPMENT_COLUMNS)}) "
            f"VALUES ({', '.join('?' * len(SHIPMENT_COLUMNS))})", data)
    return len(data)


def count() -> int:
    with connect() as conn:
        return conn.execute("SELECT COUNT(*) FROM readings").fetchone()[0]


def count_shipments() -> int:
    with connect() as conn:
        return conn.execute("SELECT COUNT(*) FROM shipments").fetchone()[0]


def latest_by_unit() -> dict[str, dict]:
    sql = """
        SELECT r.* FROM readings r
        JOIN (SELECT unit_id, MAX(timestamp) AS ts FROM readings GROUP BY unit_id) m
          ON r.unit_id = m.unit_id AND r.timestamp = m.ts
    """
    with connect() as conn:
        return {row["unit_id"]: dict(row) for row in conn.execute(sql)}


def history(unit_id: str | None = None, hours: int = 72) -> list[dict]:
    since = to_iso(datetime.now(timezone.utc) - timedelta(hours=hours))
    sql = "SELECT unit_id, timestamp, temperature FROM readings WHERE timestamp >= ?"
    args: list = [since]
    if unit_id:
        sql += " AND unit_id = ?"
        args.append(unit_id)
    with connect() as conn:
        return [dict(r) for r in conn.execute(sql + " ORDER BY timestamp", args)]


def history_by_unit(hours: int = 72) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {}
    for r in history(hours=hours):
        out.setdefault(r["unit_id"], []).append(r)
    return out


def shipments(since: datetime | None = None) -> list[dict]:
    """Shipments that arrive after `since` (all when None), oldest departure first."""
    sql, args = "SELECT * FROM shipments", []
    if since:
        sql += " WHERE arrival >= ?"
        args.append(to_iso(since))
    with connect() as conn:
        return [dict(r) for r in conn.execute(sql + " ORDER BY departed", args)]


def shipment(shipment_id: str) -> dict | None:
    with connect() as conn:
        row = conn.execute("SELECT * FROM shipments WHERE id = ?", (shipment_id,)).fetchone()
        return dict(row) if row else None
