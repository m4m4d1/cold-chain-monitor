"""Vaccine stores, puskesmas, cold-chain equipment, vaccines and temperature limits.

Places are real towns in Indonesia's 3T regions (frontier, outermost and
disadvantaged areas) in Nusa Tenggara Timur, Maluku, Papua and Papua Barat Daya.
Facility names, equipment, stock and every number the simulator produces are
FICTIONAL, so they cannot be mistaken for the real vaccine stores in these towns.

Temperature limits:
- Vaccines in the routine programme are kept at +2 to +8 °C (WHO, "Temperature
  sensitivity of vaccines" WHO/IVB/06.10 and the WHO EPI cold-chain modules;
  Permenkes No. 12/2017 on immunisation, cold-chain annex).
- Freezing damages freeze-sensitive vaccines (hepatitis B, DPT-HB-Hib, IPV, PCV,
  Td). The freeze limit of -0.5 °C is the low alarm of WHO PQS E006 30-day
  temperature recorders; here any single reading at or below it is a freeze event.
- A heat or cold excursion longer than EXCURSION_MINUTES (default 30) raises an
  alert. This is stricter than the 30-day recorder heat alarm (+8 °C for 10 hours)
  so that problems are seen early.
Verify these values against current WHO and Kemenkes guidance before official use.
"""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = Path(os.environ.get("CC_DB", ROOT / "data" / "coldchain.db"))

SAFE_LOW = 2.0       # °C, lower edge of the storage range
SAFE_HIGH = 8.0      # °C, upper edge of the storage range
FREEZE_LIMIT = -0.5  # °C, at or below this a reading is a freeze event
EXCURSION_MINUTES = int(os.environ.get("CC_EXCURSION_MINUTES", "30"))
OFFLINE_MINUTES = int(os.environ.get("CC_LOGGER_OFFLINE_MINUTES", "60"))
LOG_INTERVAL_MINUTES = 10  # a logger records one temperature every 10 minutes
RISK_WINDOW_HOURS = 72     # how far back stock-at-risk looks

LEVELS = {
    "province": {"en": "Provincial store", "id": "Gudang provinsi"},
    "district": {"en": "District store", "id": "Gudang kabupaten"},
    "puskesmas": {"en": "Puskesmas", "id": "Puskesmas"},
}

# Power supply drives the simulator: how often the electricity fails and for how long.
#   grid_genset  provincial stores: PLN grid with a backup generator (short gaps)
#   grid_weak    district stores and puskesmas on a weak rural grid (long outages)
#   solar        solar direct-drive fridge, no grid at all
POWER = {
    "grid_genset": {"outage_per_hour": 0.006, "hours": [0.5, 1, 1.5, 2]},
    "grid_weak": {"outage_per_hour": 0.012, "hours": [1, 2, 3, 4, 6, 8, 12, 16, 20]},
    "solar": {"outage_per_hour": 0.0, "hours": [0]},
}

# Equipment types. holdover_h is roughly how long the unit stays cold without power
# before it warms quickly (an ice-lined refrigerator keeps an ice lining frozen).
UNIT_TYPES = {
    "cold_room": {"en": "Walk-in cold room", "id": "Ruang dingin", "setpoint": 4.5, "holdover_h": 3},
    "ilr": {"en": "Ice-lined refrigerator (ILR)", "id": "Lemari es ILR", "setpoint": 4.5, "holdover_h": 10},
    "sdd": {"en": "Solar direct-drive fridge", "id": "Lemari es tenaga surya (SDD)", "setpoint": 3.5, "holdover_h": 0},
}

# utc_offset: WITA (+8) in NTT, WIT (+9) in Maluku and Papua.
FACILITIES = [
    # Provincial vaccine stores
    {"id": "kupang", "name": "Gudang Vaksin Sasando", "level": "province", "town": "Kupang",
     "province": "Nusa Tenggara Timur", "lat": -10.170, "lon": 123.610, "utc_offset": 8, "power": "grid_genset", "parent": None},
    {"id": "ambon", "name": "Gudang Vaksin Salawaku", "level": "province", "town": "Ambon",
     "province": "Maluku", "lat": -3.695, "lon": 128.181, "utc_offset": 9, "power": "grid_genset", "parent": None},
    {"id": "jayapura", "name": "Gudang Vaksin Tifa", "level": "province", "town": "Jayapura",
     "province": "Papua", "lat": -2.534, "lon": 140.718, "utc_offset": 9, "power": "grid_genset", "parent": None},
    {"id": "sorong", "name": "Gudang Vaksin Kasuari", "level": "province", "town": "Sorong",
     "province": "Papua Barat Daya", "lat": -0.876, "lon": 131.256, "utc_offset": 9, "power": "grid_genset", "parent": None},
    # District stores
    {"id": "soe", "name": "Depo Vaksin Mutis", "level": "district", "town": "Soe (Timor Tengah Selatan)",
     "province": "Nusa Tenggara Timur", "lat": -9.861, "lon": 124.284, "utc_offset": 8, "power": "grid_weak", "parent": "kupang"},
    {"id": "atambua", "name": "Depo Vaksin Fulan Fehan", "level": "district", "town": "Atambua (Belu)",
     "province": "Nusa Tenggara Timur", "lat": -9.106, "lon": 124.892, "utc_offset": 8, "power": "grid_weak", "parent": "kupang"},
    {"id": "masohi", "name": "Depo Vaksin Binaiya", "level": "district", "town": "Masohi (Maluku Tengah)",
     "province": "Maluku", "lat": -3.299, "lon": 128.960, "utc_offset": 9, "power": "grid_weak", "parent": "ambon"},
    {"id": "tual", "name": "Depo Vaksin Ohoi", "level": "district", "town": "Tual",
     "province": "Maluku", "lat": -5.627, "lon": 132.752, "utc_offset": 9, "power": "grid_weak", "parent": "ambon"},
    {"id": "saumlaki", "name": "Depo Vaksin Yamdena", "level": "district", "town": "Saumlaki (Kepulauan Tanimbar)",
     "province": "Maluku", "lat": -7.983, "lon": 131.293, "utc_offset": 9, "power": "grid_weak", "parent": "ambon"},
    {"id": "sentani", "name": "Depo Vaksin Cycloop", "level": "district", "town": "Sentani (Kab. Jayapura)",
     "province": "Papua", "lat": -2.564, "lon": 140.515, "utc_offset": 9, "power": "grid_weak", "parent": "jayapura"},
    {"id": "arso", "name": "Depo Vaksin Tapal Batas", "level": "district", "town": "Arso (Keerom)",
     "province": "Papua", "lat": -2.940, "lon": 140.790, "utc_offset": 9, "power": "grid_weak", "parent": "jayapura"},
    {"id": "sarmi", "name": "Depo Vaksin Pesisir Utara", "level": "district", "town": "Sarmi",
     "province": "Papua", "lat": -1.859, "lon": 138.740, "utc_offset": 9, "power": "grid_weak", "parent": "jayapura"},
    {"id": "aimas", "name": "Depo Vaksin Klawili", "level": "district", "town": "Aimas (Kab. Sorong)",
     "province": "Papua Barat Daya", "lat": -0.937, "lon": 131.346, "utc_offset": 9, "power": "grid_weak", "parent": "sorong"},
    {"id": "teminabuan", "name": "Depo Vaksin Kaibus", "level": "district", "town": "Teminabuan (Sorong Selatan)",
     "province": "Papua Barat Daya", "lat": -1.444, "lon": 132.018, "utc_offset": 9, "power": "grid_weak", "parent": "sorong"},
    # Puskesmas (health centres)
    {"id": "nikiniki", "name": "Puskesmas Bintang Timur", "level": "puskesmas", "town": "Niki-Niki",
     "province": "Nusa Tenggara Timur", "lat": -9.830, "lon": 124.460, "utc_offset": 8, "power": "grid_weak", "parent": "soe"},
    {"id": "tehoru", "name": "Puskesmas Pelita Laut", "level": "puskesmas", "town": "Tehoru",
     "province": "Maluku", "lat": -3.385, "lon": 129.497, "utc_offset": 9, "power": "solar", "parent": "masohi"},
    {"id": "elat", "name": "Puskesmas Kei Sejahtera", "level": "puskesmas", "town": "Elat (Kei Besar)",
     "province": "Maluku", "lat": -5.665, "lon": 132.985, "utc_offset": 9, "power": "solar", "parent": "tual"},
    {"id": "larat", "name": "Puskesmas Tanimbar Sehat", "level": "puskesmas", "town": "Larat",
     "province": "Maluku", "lat": -7.149, "lon": 131.771, "utc_offset": 9, "power": "solar", "parent": "saumlaki"},
    {"id": "depapre", "name": "Puskesmas Teluk Biru", "level": "puskesmas", "town": "Depapre",
     "province": "Papua", "lat": -2.462, "lon": 140.370, "utc_offset": 9, "power": "grid_weak", "parent": "sentani"},
    {"id": "klamono", "name": "Puskesmas Rimba Hijau", "level": "puskesmas", "town": "Klamono",
     "province": "Papua Barat Daya", "lat": -1.118, "lon": 131.507, "utc_offset": 9, "power": "grid_weak", "parent": "aimas"},
    {"id": "inanwatan", "name": "Puskesmas Muara Sehat", "level": "puskesmas", "town": "Inanwatan",
     "province": "Papua Barat Daya", "lat": -2.122, "lon": 132.155, "utc_offset": 9, "power": "solar", "parent": "teminabuan"},
]
FACILITY_BY_ID = {f["id"]: f for f in FACILITIES}


def _units() -> list[dict]:
    units = []
    for f in FACILITIES:
        if f["level"] == "province":
            kinds = [("cold_room", 1.0), ("ilr", 0.25)]
        elif f["level"] == "district":
            kinds = [("ilr", 0.6), ("ilr", 0.4)] if f["id"] in {"soe", "masohi", "sentani"} else [("ilr", 1.0)]
        else:
            kinds = [("sdd" if f["power"] == "solar" else "ilr", 1.0)]
        for n, (kind, share) in enumerate(kinds, start=1):
            short = {"cold_room": "cr", "ilr": "ilr", "sdd": "sdd"}[kind]
            units.append({"id": f"{f['id']}-{short}{n}", "facility_id": f["id"], "type": kind,
                          "label": f"{UNIT_TYPES[kind]['en'].split(' (')[0]} {n}", "share": share,
                          # One logger with a weak battery and patchy signal drops out more often.
                          "logger": "flaky" if f["id"] in {"sarmi", "larat"} else "normal"})
    return units


UNITS = _units()
UNIT_BY_ID = {u["id"]: u for u in UNITS}
UNIT_IDS = set(UNIT_BY_ID)

# Vaccines of the national routine immunisation programme.
#   freeze_sensitive  damaged by freezing (WHO: shake test after a freeze event)
#   heat              heat sensitivity group (WHO/IVB/06.10): high, moderate or low
VACCINES = {
    "bcg": {"en": "BCG", "id": "BCG", "freeze_sensitive": False, "heat": "moderate"},
    "bopv": {"en": "Polio drops (bOPV)", "id": "Polio tetes (bOPV)", "freeze_sensitive": False, "heat": "high"},
    "ipv": {"en": "Polio injection (IPV)", "id": "Polio suntik (IPV)", "freeze_sensitive": True, "heat": "moderate"},
    "hepb": {"en": "Hepatitis B (HB0)", "id": "Hepatitis B (HB0)", "freeze_sensitive": True, "heat": "low"},
    "dpt_hb_hib": {"en": "DPT-HB-Hib (pentavalent)", "id": "DPT-HB-Hib (pentavalen)", "freeze_sensitive": True, "heat": "moderate"},
    "mr": {"en": "Measles-rubella (MR)", "id": "Campak-rubela (MR)", "freeze_sensitive": False, "heat": "moderate"},
    "pcv": {"en": "Pneumococcal (PCV)", "id": "Pneumokokus (PCV)", "freeze_sensitive": True, "heat": "moderate"},
    "td": {"en": "Tetanus-diphtheria (Td)", "id": "Tetanus-difteri (Td)", "freeze_sensitive": True, "heat": "low"},
}

# Screening rule (an assumption of this project, not a WHO rule): stock is flagged
# "at risk, check the vaccine vial monitor (VVM)" once a unit has spent this many
# minutes above +8 °C within RISK_WINDOW_HOURS. The VVM on each vial decides.
HEAT_RISK_MINUTES = {"high": 60, "moderate": 600, "low": 1440}

# Typical stock (doses) held by one unit at each level; multiplied by the unit's share.
BASE_STOCK = {
    "province": {"bcg": 4000, "bopv": 10000, "ipv": 5000, "hepb": 3000, "dpt_hb_hib": 8000,
                 "mr": 6000, "pcv": 6000, "td": 7000},
    "district": {"bcg": 600, "bopv": 1500, "ipv": 700, "hepb": 400, "dpt_hb_hib": 1200,
                 "mr": 900, "pcv": 900, "td": 1000},
    "puskesmas": {"bcg": 60, "bopv": 160, "ipv": 70, "hepb": 40, "dpt_hb_hib": 120,
                  "mr": 90, "pcv": 90, "td": 100},
}


def unit_stock(unit_id: str) -> dict[str, int]:
    """Simulated doses per vaccine in one unit (rounded to whole vials of 10)."""
    unit = UNIT_BY_ID[unit_id]
    level = FACILITY_BY_ID[unit["facility_id"]]["level"]
    return {v: int(round(n * unit["share"] / 10) * 10) for v, n in BASE_STOCK[level].items()}


# Shipment routes from provincial to district stores and from district stores to
# puskesmas. hours is the planned travel time door to door; via are approximate
# waypoints along the road or sea lane, used to place a shipment on the map.
ROUTES = [
    {"id": "kupang-soe", "origin": "kupang", "destination": "soe", "mode": "road", "hours": 3.5, "every_days": 2,
     "via": [[-10.12, 123.83], [-9.98, 124.03]]},
    {"id": "kupang-atambua", "origin": "kupang", "destination": "atambua", "mode": "road", "hours": 8, "every_days": 3,
     "via": [[-9.98, 124.03], [-9.861, 124.284], [-9.447, 124.478]]},
    {"id": "soe-nikiniki", "origin": "soe", "destination": "nikiniki", "mode": "road", "hours": 1, "every_days": 2,
     "via": []},
    {"id": "ambon-masohi", "origin": "ambon", "destination": "masohi", "mode": "sea", "hours": 5, "every_days": 3,
     "via": [[-3.588, 128.327], [-3.333, 128.919]]},
    {"id": "ambon-tual", "origin": "ambon", "destination": "tual", "mode": "sea", "hours": 30, "every_days": 4,
     "via": [[-3.76, 128.30], [-4.60, 130.20], [-5.40, 132.20]]},
    {"id": "ambon-saumlaki", "origin": "ambon", "destination": "saumlaki", "mode": "air", "hours": 8, "every_days": 4,
     "via": []},
    {"id": "masohi-tehoru", "origin": "masohi", "destination": "tehoru", "mode": "road", "hours": 4, "every_days": 3,
     "via": [[-3.36, 129.20]]},
    {"id": "tual-elat", "origin": "tual", "destination": "elat", "mode": "sea", "hours": 3, "every_days": 4,
     "via": [[-5.60, 132.86]]},
    {"id": "saumlaki-larat", "origin": "saumlaki", "destination": "larat", "mode": "sea", "hours": 6, "every_days": 4,
     "via": [[-7.80, 131.55], [-7.45, 131.70]]},
    {"id": "jayapura-sentani", "origin": "jayapura", "destination": "sentani", "mode": "road", "hours": 1.5, "every_days": 2,
     "via": [[-2.58, 140.64]]},
    {"id": "jayapura-arso", "origin": "jayapura", "destination": "arso", "mode": "road", "hours": 3, "every_days": 3,
     "via": [[-2.66, 140.80]]},
    {"id": "jayapura-sarmi", "origin": "jayapura", "destination": "sarmi", "mode": "road", "hours": 10, "every_days": 4,
     "via": [[-2.564, 140.515], [-2.45, 139.95], [-2.10, 139.40]]},
    {"id": "sentani-depapre", "origin": "sentani", "destination": "depapre", "mode": "road", "hours": 1.5, "every_days": 3,
     "via": [[-2.52, 140.43]]},
    {"id": "sorong-aimas", "origin": "sorong", "destination": "aimas", "mode": "road", "hours": 1, "every_days": 2,
     "via": []},
    {"id": "sorong-teminabuan", "origin": "sorong", "destination": "teminabuan", "mode": "road", "hours": 6, "every_days": 3,
     "via": [[-0.937, 131.346], [-1.118, 131.507], [-1.30, 131.80]]},
    {"id": "aimas-klamono", "origin": "aimas", "destination": "klamono", "mode": "road", "hours": 1.5, "every_days": 3,
     "via": []},
    {"id": "teminabuan-inanwatan", "origin": "teminabuan", "destination": "inanwatan", "mode": "sea", "hours": 6,
     "every_days": 4, "via": [[-1.80, 132.02]]},
]
ROUTE_BY_ID = {r["id"]: r for r in ROUTES}

MODES = {
    "road": {"en": "Road", "id": "Darat"},
    "sea": {"en": "Sea", "id": "Laut"},
    "air": {"en": "Air", "id": "Udara"},
}

# Unit status, from best to worst.
STATUSES = [
    {"key": "ok", "en": "Within +2 to +8 °C", "id": "Dalam +2 s/d +8 °C", "color": "#1f9d6b"},
    {"key": "warning", "en": "Warning", "id": "Waspada", "color": "#d9a400"},
    {"key": "offline", "en": "Logger offline", "id": "Logger mati", "color": "#7a8790"},
    {"key": "alarm", "en": "Alarm", "id": "Alarm", "color": "#c8102e"},
]
STATUS_ORDER = [s["key"] for s in STATUSES]

ALERT_TYPES = {
    "heat_excursion": {"en": "Heat excursion", "id": "Suhu terlalu panas"},
    "cold_excursion": {"en": "Cold excursion", "id": "Suhu terlalu dingin"},
    "freeze": {"en": "Freeze event", "id": "Kejadian beku"},
    "logger_offline": {"en": "Logger offline", "id": "Logger tidak mengirim"},
}
