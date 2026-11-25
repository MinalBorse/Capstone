### Run-out warnings against what really happened (tuning_baseline: seeds 1001 to 1010)

Each case is one material at one plant on one as-of day. A warning is a prediction that stock goes below its safety level within 30 days; it is right if that really happened.

| Variant | Cases | Real events | Precision | Recall | F1 | Mean date error (days) |
|---|---|---|---|---|---|---|
| cover | 5060 | 1253 (25%) | 25% | 99% | 40% | 5.8 |
| naive | 5060 | 1253 (25%) | 31% | 91% | 46% | 8.9 |
