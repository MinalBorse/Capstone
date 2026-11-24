### The radar on 30 random factories (seeds 1001 to 1030)

Each factory has the same five incidents planted at random vendors, materials and dates. The rules are frozen (tuned on the dev factory only). Pass marks were written before the first run (`evaluation/simulation_targets.py`).

| Pass mark | Result | |
|---|---|---|
| enough factories | 30 (mark: at least 20) | PASS |
| at least 4 of 5 found in most factories | 97% of factories (mark: at least 80%) | PASS |
| overall recall | 95% of all planted incidents (mark: at least 85%) | PASS |
| precise in most factories | 100% of factories had precision of at least 80% (mark: at least 80%) | PASS |
| quiet clean window | 3% of factories had a false alarm there (mark: at most 10%) | PASS |
| cause right in most factories | 40% of factories reached 90% (mark: at least 60%) | FAIL |
| cause right on average | 75% (mark: at least 85%) | FAIL |

**5 of 7 marks passed.**

### How much factories differ

| | Min | 10th percentile | Median | 90th percentile | Max | Mean |
|---|---|---|---|---|---|---|
| Incidents found (of 5) | 3 | 4 | 5 | 5 | 5 | 5 |
| Precision | 83% | 90% | 97% | 100% | 100% | 96% |
| Cause accuracy | 42% | 48% | 76% | 94% | 95% | 75% |

### Which incident types are missed, and how long they take to find

| Incident type | Planted | Found | Median days to detect |
|---|---|---|---|
| DEMAND_SURGE | 30 | 27 (90%) | 15 |
| MASTER_DATA_LEADTIME | 30 | 27 (90%) | 0 |
| SCRAP_SPIKE | 30 | 29 (97%) | 2 |
| SUPPLIER_LEADTIME_DRIFT | 30 | 30 (100%) | 40 |
| PRICE_JUMP | 30 | 30 (100%) | 11 |

### The five weakest factories (re-run one with `generate.write_dataset(..., plan=random_plan(seed))`)

| Seed | Found | Precision | Cause accuracy | Clean-window alarms | Plan |
|---|---|---|---|---|---|
| 1021 | 3/5 | 100% | 75% | 0 | I1 V01 d223, I2 R13/V10 d194, I3 F03 d305 x1.85, I4 R04/V02 d370 +16%, I5 P2/R16 d288 |
| 1022 | 4/5 | 100% | 42% | 0 | I1 V07 d181, I2 R11/V08 d198, I3 F04 d366 x1.87, I4 R09/V05 d309 +17%, I5 P2/R16 d246 |
| 1020 | 4/5 | 90% | 71% | 0 | I1 V05 d303, I2 R11/V08 d202, I3 F03 d356 x1.76, I4 R06/V04 d325 +17%, I5 P1/R16 d277 |
| 1026 | 4/5 | 100% | 78% | 0 | I1 V03 d197, I2 R06/V04 d290, I3 F06 d372 x1.71, I4 R14/V10 d357 +16%, I5 P3/R12 d260 |
| 1016 | 4/5 | 100% | 90% | 0 | I1 V08 d202, I2 R08/V06 d268, I3 F03 d398 x1.7, I4 R01/V01 d337 +16%, I5 P1/R18 d242 |

Total run time 16.4 minutes (33 seconds per factory on this computer).

**Read it with care:** the factories are made by the same generator the rules were built for, so this shows how the rules behave when incidents move around, not how they behave on a real factory.