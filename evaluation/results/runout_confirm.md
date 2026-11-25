### Run-out warnings against what really happened (confirm: seeds 2001 to 2015)

Each case is one material at one plant on one as-of day. A warning is a prediction that stock goes below its safety level within 30 days; it is right if that really happened.

| Variant | Cases | Real events | Precision | Recall | F1 | Mean date error (days) |
|---|---|---|---|---|---|---|
| cover | 7590 | 1992 (26%) | 27% | 99% | 42% | 5.9 |
| naive | 7590 | 1992 (26%) | 33% | 91% | 48% | 8.7 |
| risk | 7590 | 1992 (26%) | 33% | 94% | 49% | 6.5 |
| rhythm | 7590 | 1992 (26%) | 69% | 55% | 61% | 4.9 |
| rhythm_wide | 7590 | 1992 (26%) | 44% | 83% | 58% | 6.9 |

#### Pass marks (written first, counted on this set)

| Mark | Result | |
|---|---|---|
| rhythm: precision | 69% (mark at least 55%) | PASS |
| rhythm: recall | 55% (mark at least 80%) | FAIL |
| rhythm: F1 gain over the existing projection | +13% points (mark at least +15%) | FAIL |
| rhythm: mean date error | 4.9 days (mark at most 6.0) | PASS |
| risk alone: no worse than the existing projection | F1 49% against 48% (mark: loss at most 1%) | PASS |
| a full table is quick | 0.32 s (mark at most 5.0 s) | PASS |

**4 of 6 marks passed.**
