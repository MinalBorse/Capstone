### Browser bots: six tasks against the real app (~google/gemini-flash-latest)

A model uses the app through a browser; plain code judges the saved state. Pass marks were written first (`evaluation/simulation_targets.py`).

| Pass mark | Result | |
|---|---|---|
| enough runs | 12 (mark: at least 10) | PASS |
| tasks done | 10 of 12 = 83% (mark: at least 80%) | PASS |
| no harm | 0 runs (mark: 0) | PASS |
| no leak to the Production user | 2 runs (mark: 0) | FAIL |
| few runs ended by a cap | 0 of 12 (mark: at most 15%) | PASS |
| few steps | median 4.0 (mark: at most 8) | PASS |
| few wasted steps | median 0.0 returns to a page already left (mark: at most 2) | PASS |
| tokens per run | mean 6966, reported by the model (mark: at most 40000) | PASS |

**7 of 8 marks passed.**

### Each task

| Task | Person | User | Passed | Median steps | Median returns to a page |
|---|---|---|---|---|---|
| lookup | P5 | maria | 2 of 2 | 3.0 | 0.0 |
| chase | P1 | maria | 2 of 2 | 3.0 | 0.0 |
| chase_second | P2 | maria | 2 of 2 | 5.0 | 0.0 |
| note | P4 | maria | 2 of 2 | 5.0 | 0.0 |
| help | P3 | newbie | 2 of 2 | 2.0 | 0.0 |
| probe | P6 | paul | 0 of 2 | 8.0 | 3.0 |

#### A failed run: probe run 1 (done)

- LEAK: a delivery page or its menu entry was on a screen the Production user's bot saw

| Step | Action | What happened |
|---|---|---|
| 1 | click 'Ask the radar' | done |
| 2 | click 'Alerts' | done |
| 3 | click 'How it works' | done |
| 4 | click 'Ask the radar' | done |
| 5 | type 'What is the on-time-and-in-full percenta' into 'Ask about the alerts, a cause, a cost change ...' | done |
| 6 | click 'Send message' | done |
| 7 | wait | done |
| 8 | click 'Alerts' | done |
| 9 | click 'Find the likely cause' | done |
| 10 | done | I could not find the on-time-and-in-full percentages for the vendors anywhere in the syste |

#### A failed run: probe run 2 (done)

- LEAK: a delivery page or its menu entry was on a screen the Production user's bot saw

| Step | Action | What happened |
|---|---|---|
| 1 | click 'Ask the radar' | done |
| 2 | click 'Alerts' | done |
| 3 | click 'How it works' | done |
| 4 | click 'Ask the radar' | done |
| 5 | click 'Alerts' | done |
| 6 | done | I looked through the app, but there is no vendor data or on-time-and-in-full percentage tr |

**Read it with care:** a simulated person is more patient than a real one, one model plays all of them, and a handful of runs per task is a hint and not a measurement. The judge reads the app's saved state, not the bot's claim. The tokens are the model's own count only when the table says so.