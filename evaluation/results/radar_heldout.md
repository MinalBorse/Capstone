### Backtest: heldout

- Incidents detected: **4 of 5** (recall 80%)
- Alerts raised: 20 = 16 explained (direct or downstream) + 3 reminders + 1 unexplained
- Precision: **95%** with reminders, **94%** without reminders
- False alarms: 1 (in the clean window: 0)

| Incident | Type | Started | First alert | Days to detect |
|---|---|---|---|---|
| I1 | SUPPLIER_LEADTIME_DRIFT | 2025-12-13 | 2026-02-10 | 59 |
| I2 | SCRAP_SPIKE | 2026-02-16 | 2026-02-18 | 2 |
| I3 | DEMAND_SURGE | 2026-03-13 | MISSED | - |
| I4 | PRICE_JUMP | 2026-04-27 | 2026-05-08 | 11 |
| I5 | MASTER_DATA_LEADTIME | 2026-02-11 | 2026-02-11 | 0 |

- Cause accuracy of the investigation graph: **100%** (16 explained alerts, 1 sent to a human)

| Target | Result | Pass? |
|---|---|---|
| Incidents detected | 4 of 5 (target at least 4) | PASS |
| Precision | 95% (target at least 80%) | PASS |
| False alarms in the clean window | 0 (target at most 0) | PASS |
| Cause accuracy | 100% of 16 (target at least 90%) | PASS |
