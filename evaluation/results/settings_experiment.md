# Model settings experiment (openai/gpt-6-luna)

Decision rule, written before the first run: adopt a setting only if the hard-case pass rate drops by at most 2 points AND cost or time falls by at least 20 percent.

| Setting | Runs | Hard pass rate (mean, lowest to highest run) | All cases (mean) | Avg seconds | Avg cost per run | Avg tokens |
|---|---|---|---|---|---|---|
| default (temperature 0) | 3 | 96% (94% to 100%) | 97% | 4.9 s | $0.0101 | 5616 |
| temperature 0.7 | 3 | 92% (88% to 94%) | 95% | 4.7 s | $0.0094 | 5696 |
| reasoning effort low | 3 | 92% (88% to 94%) | 95% | 5.3 s | $0.0085 | 5824 |
| reasoning effort high | 3 | 98% (94% to 100%) | 97% | 7.3 s | $0.0129 | 5872 |

## Verdict per setting

| Setting | Hard pass rate change | Cost saving | Time saving | Adopt? |
|---|---|---|---|---|
| temperature 0.7 | -3.9 points | +7% | +4% | no: hard pass rate drops 3.9 points (limit 2); saves only 7% (needs 20%) |
| reasoning effort low | -3.9 points | +16% | -9% | no: hard pass rate drops 3.9 points (limit 2); saves only 16% (needs 20%) |
| reasoning effort high | +2.0 points | -27% | -49% | no: saves only -27% (needs 20%) |

## Decision

**default (temperature 0)**: no non-default setting met the rule, so the default stays.
