### Backtest: dev

- Incidents detected: **5 of 5** (recall 100%)
- Alerts raised: 20 = 15 explained (direct or downstream) + 4 reminders + 1 unexplained
- Precision: **95%** with reminders, **94%** without reminders
- False alarms: 1 (in the clean window: 0)

| Incident | Type | Started | First alert | Days to detect |
|---|---|---|---|---|
| I1 | SUPPLIER_LEADTIME_DRIFT | 2025-11-28 | 2026-01-19 | 52 |
| I2 | SCRAP_SPIKE | 2026-02-20 | 2026-02-24 | 4 |
| I3 | DEMAND_SURGE | 2026-03-28 | 2026-04-13 | 16 |
| I4 | PRICE_JUMP | 2026-05-27 | 2026-06-04 | 8 |
| I5 | MASTER_DATA_LEADTIME | 2026-02-26 | 2026-02-26 | 0 |

- Cause accuracy of the investigation graph: **100%** (15 explained alerts, 0 sent to a human)

| Target | Result | Pass? |
|---|---|---|
| Incidents detected | 5 of 5 (target at least 5) | PASS |
| Precision | 95% (target at least 80%) | PASS |
| False alarms in the clean window | 0 (target at most 0) | PASS |
| Cause accuracy | 100% of 15 (target at least 90%) | PASS |
