### The cause finder, before and after (2026-11-25)

Code only, no AI. Made with `evaluation/cause_lab.py`. The marks were written first (`CAUSE_FINDER` in `evaluation/simulation_targets.py`).

#### Never-seen factories, seeds 2001 to 2015 (the confirmation set, scored once on the candidate and once on the final code)

| True cause | Alerts | Before | After |
|---|---|---|---|
| vendor_slowdown | 150 | 61 of 150 (41%) | 147 of 150 (98%) |
| master_data_error | 77 | 77 of 77 (100%) | 77 of 77 (100%) |
| bad_batch | 14 | 14 of 14 (100%) | 14 of 14 (100%) |
| price_increase | 32 | 31 of 32 (97%) | 31 of 32 (97%) |
| demand_surge | 22 | 17 of 22 (77%) | 17 of 22 (77%) |
| **all** | 295 | 200 of 295 (68%) | 286 of 295 (97%) |

Confident wrong answers (a cause claimed with confidence that was wrong): **93 before, 7 after**. Alerts sent to a human: 9 before, 9 after.

Per factory (after): 87% of the factories have at least 90% of their causes right (old mark: 60%); the mean per factory is 96% (old mark: 85%).

#### Tuning factories, seeds 1001 to 1010 (looked at while designing; optimistic)

| True cause | Alerts | Before | After |
|---|---|---|---|
| vendor_slowdown | 129 | 53 of 129 (41%) | 129 of 129 (100%) |
| master_data_error | 54 | 54 of 54 (100%) | 54 of 54 (100%) |
| bad_batch | 10 | 10 of 10 (100%) | 10 of 10 (100%) |
| price_increase | 20 | 20 of 20 (100%) | 20 of 20 (100%) |
| demand_surge | 13 | 6 of 13 (46%) | 5 of 13 (38%) |
| **all** | 226 | 143 of 226 (63%) | 218 of 226 (96%) |
