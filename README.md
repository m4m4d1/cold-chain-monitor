# Vaccine Cold-Chain Monitor

**Pemantau Rantai Dingin Vaksin** for Indonesia's remote (3T) regions.

Monitors vaccine fridges, cold rooms and cold boxes from provincial stores to puskesmas in Nusa
Tenggara Timur, Maluku, Papua and Papua Barat Daya: temperature excursions, freeze events,
shipments on the road and vaccine stock at risk.

> Week 10 of Nusantara Intel: one new open-source
> information system for Indonesia every week, built in public one step per day.

## Monitored facilities

21 facilities in real towns of the 3T regions (*terdepan, terluar, tertinggal*):

- **Provincial stores** in Kupang, Ambon, Jayapura and Sorong.
- **District stores** in Soe, Atambua, Masohi, Tual, Saumlaki, Sentani, Arso, Sarmi, Aimas and
  Teminabuan.
- **Puskesmas** in Niki-Niki, Tehoru, Elat, Larat, Depapre, Klamono and Inanwatan.

Equipment: walk-in cold rooms, ice-lined refrigerators (ILR) and solar direct-drive fridges, each
with a temperature logger, plus cold boxes and vaccine carriers for shipments.

Facility names are fictional and every number is simulated.

## Temperature limits

| Rule | Value | Source |
|------|-------|--------|
| Storage range | +2 to +8 °C | WHO cold-chain guidance; Permenkes 12/2017 on immunisation |
| Freeze event | any reading at or below −0.5 °C | low alarm of WHO PQS E006 30-day temperature recorders |
| Excursion alert | outside +2 to +8 °C for more than 30 minutes | project setting, configurable |
| Logger offline | no reading for more than 60 minutes | project setting, configurable |

Verify these values against current WHO and Kemenkes guidance before official use.

## Roadmap this week

- [x] Mon: scaffold, facilities and data model
- [x] Tue: logger and shipment simulator and storage
- [x] Wed: REST API, excursion detection and alerts
- [x] Thu: dashboard
- [x] Fri: map, shipments and alerts panel
- [ ] Sat: Docker, tests and documentation
- [ ] Sun: live demo and v1.0 release

## License

MIT
