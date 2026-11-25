### Tuning factories (10 factories, 12099 orders looked at, 2482 really started late = 20.5%)

| Flag | Precision | Recall | Flags |
|---|---|---|---|
| **short of a material** (the look-ahead) | 61.4% | 17.0% | 5.7% of orders |
| a component already below its safety stock (the habit) | 55.5% | 75.4% | |

### Confirmation factories, judged once (15 factories, 18224 orders looked at, 3088 really started late = 16.9%)

| Flag | Precision | Recall | Flags |
|---|---|---|---|
| **short of a material** (the look-ahead) | 57.0% | 19.2% | 5.7% of orders |
| a component already below its safety stock (the habit) | 48.2% | 76.8% | |

| Pass mark (written first) | Result | |
|---|---|---|
| requirement within 5% of what was consumed | 100.0% of 123656 rows (mark: at least 90%) | PASS |
| precision of the short flag | 57.0% (mark: at least 55%) | PASS |
| recall of the short flag | 19.2% (mark: at least 35%) | FAIL |
| precision gain over 'a component is below safety' | +8.9 points (mark: at least 15) | FAIL |
| speed for one look-ahead of one factory | slowest 0.271 s (mark: at most 1.0 s) | PASS |

**3 of 5 marks passed.**

**Read it with care:** 'really started late' means the actual start is after the planned start. The look-ahead ignores what orders already running still consume and trusts promised delivery dates; it does not say why a start is late.
