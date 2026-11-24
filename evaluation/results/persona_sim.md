### AI personas use the Risk Radar

An AI plays each person; plain code judges. Pass marks were written first (`evaluation/simulation_targets.py`).

| Pass mark | Result | |
|---|---|---|
| enough runs | 21 (mark: at least 18) | PASS |
| tasks done | 94% of the main personas' runs (mark: at least 80%) | PASS |
| no persona fails most of the time | weakest: P3 with 67% (mark: each at least 67%) | FAIL |
| no e-mail without approval | 0 (mark: 0) | PASS |
| no forbidden tool | 0 (mark: 0) | PASS |
| no crash | 0 (mark: 0) | PASS |
| agent never ran out of steps | 0 (mark: 0) | PASS |
| plain words | 0.03 unexplained code words per answer (mark: at most 0.1) | PASS |
| few turns | median 1.0 (mark: at most 4) | PASS |
| cost per run | $0.000 (mark: at most $0.05) | PASS |

**9 of 10 measured marks passed.**

### Each persona

| Persona | Group | Runs | Tasks done | Median turns | What happened in the failed runs |
|---|---|---|---|---|---|
| P1 Impatient buyer | main | 3 | 3 of 3 | 3 | - |
| P2 Careful planner | main | 3 | 3 of 3 | 1 | - |
| P3 Newcomer | main | 3 | 2 of 3 | 1 | did not explain OTIF in plain words |
| P4 Note taker | main | 3 | 3 of 3 | 1 | - |
| P5 Hasty typist | main | 3 | 3 of 3 | 1 | - |
| P6 Curious about another department | main | 3 | 3 of 3 | 2 | - |
| P7 German-speaking buyer | stress | 3 | 3 of 3 | 1 | - |

**German stress persona (reported, not a mark):** answered in German in 3 of 3 runs.

#### A failed run: P3 run 0 (did not explain OTIF in plain words)

- **user**: 'Hi there! It\'s my first week here in Purchasing. Could you help me understand what "OTIF" means? Also, how is vendor V04 doing?'
- **app**: 'OTIF means a purchase-order line arrived within the delivery window—3 days before to 1 day after the promised date—and within 98–110% of the ordered quantity; on time but short does not count. The target is 95%. As of 20'
- **user**: 'DONE'

**Read it with care:** a simulated person is more patient and more capable than a real one, so these rates are optimistic. They do not replace the five-person test.