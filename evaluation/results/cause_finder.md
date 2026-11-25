### The cause finder, before and after (2026-11-25)

Code only, no AI. Made with `evaluation/cause_lab.py`. The marks were written first (`CAUSE_FINDER` in `evaluation/simulation_targets.py`). Two scorings: **strict** (the official one: the first incident that explains an alert) and **any explaining cause** (right if the answer is the cause of any incident that explains the alert; 4% of alerts are explained by two).

#### Never-seen factories, seeds 2001 to 2015

| True cause | Alerts | Original, strict | Original, any explaining cause | Final, strict | Final, any explaining cause |
|---|---|---|---|---|---|
| vendor_slowdown | 150 | 61 of 150 (41%) | 61 of 150 (41%) | 147 of 150 (98%) | 148 of 150 (99%) |
| master_data_error | 77 | 77 of 77 (100%) | 77 of 77 (100%) | 77 of 77 (100%) | 77 of 77 (100%) |
| bad_batch | 14 | 14 of 14 (100%) | 14 of 14 (100%) | 14 of 14 (100%) | 14 of 14 (100%) |
| price_increase | 32 | 31 of 32 (97%) | 31 of 32 (97%) | 31 of 32 (97%) | 31 of 32 (97%) |
| demand_surge | 22 | 17 of 22 (77%) | 20 of 22 (91%) | 17 of 22 (77%) | 20 of 22 (91%) |
| **all** | 295 | 200 (68%) | 203 (69%) | 286 (97%) | 290 (98%) |

Confident wrong answers: **93 before, 7 after**. Alerts sent to a human: 9 before, 9 after. Alerts explained by more than one cause: 9 of 295.

Per factory (after): 87% of the factories have at least 90% of their causes right (old mark: 60%); the mean per factory is 96% (old mark: 85%).

#### Tuning factories, seeds 1001 to 1010 (looked at while designing; optimistic)

| True cause | Alerts | Original, strict | Original, any explaining cause | Final, strict | Final, any explaining cause |
|---|---|---|---|---|---|
| vendor_slowdown | 129 | 53 of 129 (41%) | 55 of 129 (43%) | 129 of 129 (100%) | 129 of 129 (100%) |
| master_data_error | 54 | 54 of 54 (100%) | 54 of 54 (100%) | 54 of 54 (100%) | 54 of 54 (100%) |
| bad_batch | 10 | 10 of 10 (100%) | 10 of 10 (100%) | 10 of 10 (100%) | 10 of 10 (100%) |
| price_increase | 20 | 20 of 20 (100%) | 20 of 20 (100%) | 20 of 20 (100%) | 20 of 20 (100%) |
| demand_surge | 13 | 6 of 13 (46%) | 12 of 13 (92%) | 5 of 13 (38%) | 11 of 13 (85%) |
| **all** | 226 | 143 (63%) | 151 (67%) | 218 (96%) | 224 (99%) |

Alerts explained by more than one cause: 12 of 226.

**Reading it.** The vendor-slowdown gain (41% to 98%) does not depend on the scoring. The demand surge looks weak under the strict scoring (77%) but the original finder already scored 91% under the lenient one; the lower strict figure is an alert that two planted incidents explain being marked right for only one cause.