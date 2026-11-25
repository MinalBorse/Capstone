### The impact chain against an independent computation (25 factories, 3 as-of days, every vendor: 750 cases)

| Pass mark (written first) | Result | |
|---|---|---|
| exact match with the independent computation | 750 of 750 cases (mark: 100%) | PASS |
| invariants hold | 750 of 750 cases (mark: 100%) | PASS |
| no customer data in the Purchasing view | 0 leaks (mark: at most 0) | PASS |
| fast | 95th percentile 0.592 s, slowest 0.744 s over 150 calls (mark: at most 2.0 s) | PASS |

**4 of 4 marks passed.**

Reported, not marked: the vendor with the most exposure stands behind a median of 100% of the open customer orders in a factory (at most 100%).

**Read it with care:** this proves the chain is exact, private and fast. It does not prove that an exposed order becomes late: the practice data has no link between material shortages and late customer orders.
