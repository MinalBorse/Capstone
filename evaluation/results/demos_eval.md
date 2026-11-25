**DEMONSTRATION DATA: the maintenance and safety tables are invented and not connected to production.**

### Tuning factories (6 factories, 18 planted incidents)

| Incident | Found | How many |
|---|---|---|
| MACHINE_BREAKDOWNS | 100% | 6 |
| INSPECTION_LAPSE | 100% | 6 |
| NEAR_MISS_CLUSTER | 100% | 6 |

Recall 100.0%; 0.0 false alarms and 11.5 alerts per factory; median 4.0 days to the first alert.

### Confirmation factories, judged once (10 factories, 30 planted incidents)

| Incident | Found | How many |
|---|---|---|
| MACHINE_BREAKDOWNS | 100% | 10 |
| INSPECTION_LAPSE | 100% | 10 |
| NEAR_MISS_CLUSTER | 100% | 10 |

Recall 100.0%; 0.0 false alarms and 12.2 alerts per factory; median 6.0 days to the first alert.

| Pass mark (written first) | Result | |
|---|---|---|
| recall over all planted incidents | 100.0% (mark: at least 80%) | PASS |
| recall of each of the three kinds | MACHINE_BREAKDOWNS 100%, INSPECTION_LAPSE 100%, NEAR_MISS_CLUSTER 100% (mark: each at least 60%) | PASS |
| false alarms per factory | 0.0 (mark: at most 2.0) | PASS |
| median days from the start to the first alert | 6.0 days (mark: at most 21) | PASS |
| speed: the three rules for one day | slowest 0.038 s (mark: at most 0.5 s) | PASS |
| the summaries equal the independent computation | 60 of 60 (mark: 100%) | PASS |
| no personal data in a safety table or output | 0 (mark: at most 0) | PASS |

**7 of 7 marks passed.**

**Read it with care:** the data is invented and the incidents are planted with clean windows; this shows that the modules work and are tested, and says nothing about a real plant.
