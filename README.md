# Vaccine Cold-Chain Monitor

**Pemantau Rantai Dingin Vaksin** for Indonesia's remote (3T) regions.

Monitors vaccine fridges, cold rooms and cold boxes from provincial stores to puskesmas in Nusa
Tenggara Timur, Maluku, Papua and Papua Barat Daya: temperature excursions, freeze events,
shipments on the road and vaccine stock at risk.

> Week 10 of Nusantara Intel: one new open-source
> information system for Indonesia every week, built in public one step per day.

## Features

- **21 facilities** in real towns of the 3T regions: provincial stores in Kupang, Ambon, Jayapura
  and Sorong; ten district stores; seven puskesmas from Niki-Niki to Inanwatan. 28 cold rooms,
  ice-lined refrigerators and solar fridges, each with a temperature logger (one reading every
  10 minutes).
- **Excursion detection**: heat (above +8 °C), cold (below +2 °C) and freeze (−0.5 °C or lower)
  episodes with their duration, peak and cumulative exposure.
- **Alerts** for any freeze event, excursions longer than 30 minutes and loggers that stop
  reporting.
- **Stock at risk**: doses of freeze-sensitive vaccines in a unit that froze (shake test), and
  vaccines whose heat budget was used up (check the vaccine vial monitor).
- **Shipments** in cold boxes from provincial to district stores and on to puskesmas, by road,
  sea and air, with their own temperature trace, position and delay.
- **Bilingual dashboard** (English / Bahasa Indonesia): summary, facility table, unit cards,
  72-hour charts with the +2 to +8 °C band, map with shipments on the road, and alerts.
- **REST API** with interactive docs at `/docs`, including an endpoint for real loggers.
- **Simulator** with compressor cycles, door openings during immunisation sessions, power
  outages on weak rural grids, solar fridges warming at night after cloudy days, thermostat
  faults that freeze vaccines, logger dropouts, badly conditioned ice packs and delayed boats.

## Run it

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Open http://localhost:8000 for the dashboard and http://localhost:8000/docs for the API.
On first start the database is filled with 72 hours of simulated readings and shipments, and a
new reading per logger is added every 10 minutes.

With Docker:

```bash
docker build -t cold-chain-monitor .
docker run -p 8000:8000 -v cc-data:/data cold-chain-monitor
```

## Configuration

| Variable | Default | Meaning |
|----------|---------|---------|
| `CC_DB` | `data/coldchain.db` | SQLite database file |
| `CC_SIMULATE` | `1` | `0` turns the simulator off (use with real loggers) |
| `CC_SIM_INTERVAL` | `600` | Seconds between simulated readings |
| `CC_API_KEY` | not set | If set, `POST /api/readings` needs the header `X-API-Key` |
| `CC_EXCURSION_MINUTES` | `30` | A heat or cold excursion longer than this raises an alert |
| `CC_LOGGER_OFFLINE_MINUTES` | `60` | Silence after which a logger counts as offline |

## API

| Method | Path | Returns |
|--------|------|---------|
| GET | `/api/facilities` | All stores and puskesmas with their units, status and stock at risk |
| GET | `/api/facilities/{id}` | One facility, with the excursions of each unit (72 hours) |
| GET | `/api/units/{id}/readings?hours=72&step=10` | Temperature history of one unit (`step` = minutes per point) |
| GET | `/api/shipments?hours=72` | Shipments on the road or recently delivered, with position and temperature |
| GET | `/api/shipments/{id}/readings` | Temperature trace of one cold box |
| GET | `/api/summary` | Units per status, doses at risk, shipments on the road, alerts |
| GET | `/api/alerts?hours=24&type=freeze` | Freeze events, excursions and offline loggers |
| GET | `/api/meta` | Limits, vaccines, equipment types and labels |
| POST | `/api/readings` | Store a logger reading; returns its zone and the unit's status |

Send a reading from a real logger (a cold box reports under its shipment id):

```bash
curl -X POST http://localhost:8000/api/readings \
  -H "Content-Type: application/json" \
  -d '{"unit_id": "soe-ilr1", "temperature": 5.2}'
```

## How the cold chain is checked

| Rule | Value | Source |
|------|-------|--------|
| Storage range | +2 to +8 °C | WHO cold-chain guidance; Permenkes 12/2017 on immunisation |
| Freeze event | any reading at or below −0.5 °C | low alarm of WHO PQS E006 30-day temperature recorders |
| Excursion alert | outside +2 to +8 °C for more than 30 minutes | project setting (`CC_EXCURSION_MINUTES`) |
| Logger offline | no reading for more than 60 minutes | project setting (`CC_LOGGER_OFFLINE_MINUTES`) |

An **excursion** is a run of consecutive readings on the same side of the range; each reading
counts as one 10-minute logging interval. A logger gap longer than the offline limit splits a run.

**Unit status**: *alarm* when the unit is freezing now or the current excursion has lasted longer
than the limit; *warning* when it is out of range for a shorter time, or had an alert in the last
24 hours; *logger offline*; otherwise *within range*.

**Stock at risk** looks back 72 hours:

| Vaccine group | At risk when | Action |
|---------------|--------------|--------|
| Freeze-sensitive: hepatitis B, DPT-HB-Hib, IPV, PCV, Td | the unit had any freeze event | shake test |
| Very heat-sensitive: bOPV | 60 minutes or more above +8 °C | check the VVM |
| Moderately heat-sensitive: BCG, MR, IPV, DPT-HB-Hib, PCV | 600 minutes (10 hours) or more above +8 °C | check the VVM |
| Least heat-sensitive: hepatitis B, Td | 1,440 minutes (24 hours) or more above +8 °C | check the VVM |

The heat groups follow WHO's "Temperature sensitivity of vaccines" (WHO/IVB/06.10). The minute
budgets are a screening assumption of this project, not a WHO rule: the vaccine vial monitor on
each vial decides whether a vaccine can still be used.

## Tests

```bash
pytest -q
```

## Notes

The demo data is simulated: the towns are real, but facility names, equipment, stock, shipments
and temperatures are fictional. Check current WHO and Kemenkes guidance before using the limits
for official purposes.

## Roadmap this week

- [x] Mon: scaffold, facilities and data model
- [x] Tue: logger and shipment simulator and storage
- [x] Wed: REST API, excursion detection and alerts
- [x] Thu: dashboard
- [x] Fri: map, shipments and alerts panel
- [x] Sat: Docker, tests and documentation
- [ ] Sun: live demo and v1.0 release

## License

MIT
