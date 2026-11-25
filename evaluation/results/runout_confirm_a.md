### Run-out warnings against what really happened (confirm_a: seeds 2001 to 2015)

Each case is one material at one plant on one as-of day. A warning is a prediction that stock goes below its safety level within 30 days; it is right if that really happened.

| Variant | Cases | Real events | Precision | Recall | F1 | Mean date error (days) |
|---|---|---|---|---|---|---|
| cover | 7590 | 1992 (26%) | 27% | 99% | 42% | 5.9 |
| naive | 7590 | 1992 (26%) | 33% | 91% | 48% | 8.7 |
