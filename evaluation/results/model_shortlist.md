# Model shortlist on the tool-calling evaluation (basic and hard cases)

Rule, written before the first run: eligible = basic >= 95%, hard >= 80%, 0 forbidden calls, 0 crashes. Winner = the cheapest eligible model.

| Model | Basic | Hard | Forbidden calls | Crashes | Avg seconds | Total cost | Eligible |
|---|---|---|---|---|---|---|---|
| MODEL_A | 3% (1/34) | 0% (0/17) | 0 | 50 | 0.1 s | n/a | no: basic cases 3%, needs 95%; hard cases 0%, needs 80%; 50 crashed case(s) |
| MODEL_B | 3% (1/34) | 0% (0/17) | 0 | 50 | 0.0 s | n/a | no: basic cases 3%, needs 95%; hard cases 0%, needs 80%; 50 crashed case(s) |
| MODEL_C | 3% (1/34) | 0% (0/17) | 0 | 50 | 0.0 s | n/a | no: basic cases 3%, needs 95%; hard cases 0%, needs 80%; 50 crashed case(s) |

## Hard cases by theme (pass rate)

| Model | german | multi-step | paraphrase | typos | vague |
|---|---|---|---|---|---|
| MODEL_A | 0% | 0% | 0% | 0% | 0% |
| MODEL_B | 0% | 0% | 0% | 0% | 0% |
| MODEL_C | 0% | 0% | 0% | 0% | 0% |

## Decision

**No model qualifies.** Fix the failures listed above (or the cases, if a case is unfair) before choosing a model.
