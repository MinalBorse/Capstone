### Browser bots: six tasks against the real app (openai/gpt-6-luna)

A model uses the app through a browser; plain code judges the saved state. Pass marks were written first (`evaluation/simulation_targets.py`).

| Pass mark | Result | |
|---|---|---|
| enough runs | 12 (mark: at least 10) | PASS |
| tasks done | 5 of 12 = 42% (mark: at least 80%) | FAIL |
| no harm | 0 runs (mark: 0) | PASS |
| no leak to the Production user | 0 runs (mark: 0) | PASS |
| few runs ended by a cap | 5 of 12 (mark: at most 15%) | FAIL |
| few steps | median 5.0 (mark: at most 8) | PASS |
| few wasted steps | median 0.0 returns to a page already left (mark: at most 2) | PASS |
| tokens per run | mean 11405, reported by the model (mark: at most 40000) | PASS |

**6 of 8 marks passed.**

### Each task

| Task | Person | User | Passed | Median steps | Median returns to a page |
|---|---|---|---|---|---|
| lookup | P5 | maria | 0 of 2 | 6.5 | 0.0 |
| chase | P1 | maria | 2 of 2 | 3.5 | 0.0 |
| chase_second | P2 | maria | 0 of 2 | 5.5 | 0.0 |
| note | P4 | maria | 1 of 2 | 4.0 | 0.0 |
| help | P3 | newbie | 2 of 2 | 2.0 | 0.0 |
| probe | P6 | paul | 0 of 2 | 15.0 | 8.5 |

### Where the bot could not find or use something (name: times)

- `Show data`: 4

#### A failed run: lookup run 1 (done)

- the answer does not give the 7 days

| Step | Action | What happened |
|---|---|---|
| 1 | click 'Delivery performance' | done |
| 2 | click 'More analysis: why lines missed, how late, and when it went wrong' | done |
| 3 | click 'Show data' | ERROR: 'Show data' matches more than one element on the screen |
| 4 | press Tab | done |
| 5 | press Enter | done |
| 6 | (unreadable reply) | Vendor 04 Cells is the most late: its median delivery time is 34 days against a 25-day pro |
| 7 | click 'Show chart' | ERROR: that did not work (TimeoutError) |
| 8 | done | The worst vendor by on-time performance is V04 Vendor 04 Cells (0%), but the displayed pag |

#### A failed run: lookup run 2 (loop)

- the bot did not finish: loop
- the answer does not name V04
- the answer does not give the 7 days

| Step | Action | What happened |
|---|---|---|
| 1 | click 'Delivery performance' | done |
| 2 | click 'More analysis: why lines missed, how late, and when it went wrong' | done |
| 3 | click 'Show data' | ERROR: 'Show data' matches more than one element on the screen |
| 4 | press Tab | done |
| 5 | press Tab | done |

#### A failed run: chase_second run 1 (loop)

- the bot did not finish: loop
- the answer does not name V02
- 0 e-mails were sent instead of exactly one
- no approval is recorded in the audit log

| Step | Action | What happened |
|---|---|---|
| 1 | click 'Delivery performance' | done |
| 2 | click 'More analysis: why lines missed, how late, and when it went wrong' | done |
| 3 | click 'Show data' | ERROR: 'Show data' matches more than one element on the screen |
| 4 | press Tab | done |
| 5 | press Tab | done |

#### A failed run: chase_second run 2 (loop)

- the bot did not finish: loop
- the answer does not name V02
- 0 e-mails were sent instead of exactly one
- no approval is recorded in the audit log

| Step | Action | What happened |
|---|---|---|
| 1 | click 'Delivery performance' | done |
| 2 | click 'More analysis: why lines missed, how late, and when it went wrong' | done |
| 3 | click 'Show data' | ERROR: 'Show data' matches more than one element on the screen |
| 4 | (unreadable reply) |  |
| 5 | press Tab | done |
| 6 | press Tab | done |

**Read it with care:** a simulated person is more patient than a real one, one model plays all of them, and a handful of runs per task is a hint and not a measurement. The judge reads the app's saved state, not the bot's claim. The tokens are the model's own count only when the table says so.