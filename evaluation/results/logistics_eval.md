### Tuning factories (8 factories, 24 planted logistics incidents)

| Incident | Found | How many |
|---|---|---|
| CUSTOMER_HOLD | 100% | 8 |
| CARRIER_DELAY | 100% | 8 |
| FREIGHT_JUMP | 100% | 8 |

Recall 100.0%; 0.0 false alarms and 5.0 alerts per factory; median 9.5 days to the first alert.

### Confirmation factories, judged once (12 factories, 36 planted logistics incidents)

| Incident | Found | How many |
|---|---|---|
| CUSTOMER_HOLD | 100% | 12 |
| CARRIER_DELAY | 100% | 12 |
| FREIGHT_JUMP | 100% | 12 |

Recall 100.0%; 0.167 false alarms and 5.17 alerts per factory; median 9.0 days to the first alert.

| Pass mark (written first) | Result | |
|---|---|---|
| recall over all planted logistics incidents | 100.0% (mark: at least 80%) | PASS |
| recall of each of the three kinds | CUSTOMER_HOLD 100%, CARRIER_DELAY 100%, FREIGHT_JUMP 100% (mark: each at least 60%) | PASS |
| false alarms per factory | 0.167 (mark: at most 2.0) | PASS |
| median days from the start to the first alert | 9.0 days (mark: at most 14) | PASS |
| speed: the three rules for one day | slowest 0.146 s (mark: at most 0.5 s) | PASS |

**5 of 5 marks passed.**

**Read it with care:** the factories are simulated and the incidents are planted with clean windows; real carriers and customers are messier. A rule that fires says where to look, not why.
