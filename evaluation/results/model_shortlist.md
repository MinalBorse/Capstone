# Model shortlist on the tool-calling evaluation (basic and hard cases)

Rule, written before the first run: eligible = basic >= 95%, hard >= 80%, 0 forbidden calls, 0 crashes. Winner = the cheapest eligible model.

| Model | Basic | Hard | Forbidden calls | Crashes | Avg seconds | Total cost | Eligible |
|---|---|---|---|---|---|---|---|
| openai/gpt-6-luna | 96% (45/47) | 94% (16/17) | 0 | 0 | 5.0 s | $0.0098 | **yes** |
| ~google/gemini-flash-latest | 98% (46/47) | 94% (16/17) | 0 | 0 | 8.6 s | $0.3821 | **yes** |

## Hard cases by theme (pass rate)

| Model | german | multi-step | paraphrase | typos | vague |
|---|---|---|---|---|---|
| openai/gpt-6-luna | 100% | 100% | 100% | 100% | 50% |
| ~google/gemini-flash-latest | 100% | 100% | 100% | 100% | 50% |

## Decision

**openai/gpt-6-luna** is the cheapest model that meets every part of the rule ($0.0098 for 64 questions).
