# Changelog

## Unreleased

- Dockerfile, tests for the logger ingest endpoint and API key, and full documentation.
- Map of stores and puskesmas (colour by status) with shipments on the road, and a 24-hour alerts
  panel linked to the facility detail.
- Bilingual (EN/ID) dashboard: summary, facility table, unit cards, stock at risk and a 72-hour
  temperature chart with the +2 to +8 °C band.
- REST API: facilities, units, shipments, summary, alerts and a logger ingest endpoint (`/docs` for details).
- Excursion detection, cumulative exposure, unit status and stock at risk (shake test, VVM check).
- Temperature logger simulator (compressor cycles, door openings, power outages, solar nights,
  freezing faults, logger dropouts) and cold-box shipments, with SQLite storage
  (`python -m app.simulator --hours 72`).
- Project scaffold, 21 vaccine stores and puskesmas in NTT, Maluku and Papua, equipment, vaccines
  and the logger data model (+2 to +8 °C, freeze limit −0.5 °C).
