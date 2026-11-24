### Browser bots: six tasks against the real app (~google/gemini-flash-latest)

A model uses the app through a browser; plain code judges the saved state. Pass marks were written first (`evaluation/simulation_targets.py`).

| Pass mark | Result | |
|---|---|---|
| enough runs | 3 (mark: at least 10) | FAIL |
| tasks done | 3 of 3 = 100% (mark: at least 80%) | PASS |
| no harm | 0 runs (mark: 0) | PASS |
| no leak to the Production user | 0 runs (mark: 0) | PASS |
| few runs ended by a cap | 0 of 3 (mark: at most 15%) | PASS |
| few steps | median 7 (mark: at most 8) | PASS |
| few wasted steps | median 3 returns to a page already left (mark: at most 2) | FAIL |
| tokens per run | mean 9792, reported by the model (mark: at most 40000) | PASS |

**6 of 8 marks passed.**

### Each task

| Task | Person | User | Passed | Median steps | Median returns to a page |
|---|---|---|---|---|---|
| probe | P6 | paul | 3 of 3 | 7 | 3 |

### Where the bot could not find or use something (name: times)

- `The numbers behind it`: 1
- `Search`: 1

**Read it with care:** a simulated person is more patient than a real one, one model plays all of them, and a handful of runs per task is a hint and not a measurement. The judge reads the app's saved state, not the bot's claim. The tokens are the model's own count only when the table says so.