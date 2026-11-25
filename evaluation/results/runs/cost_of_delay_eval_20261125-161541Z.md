# Run record: cost_of_delay_eval (2026-11-25 16:15:41 UTC)

- Mode: full
- Model: none
- Commit: unknown
- Verdict: 2 of 2 marks passed
- Official report replaced: yes

---

### The cost of delay against an independent computation (25 factories, 3 days, every vendor: 750 cases)

| Pass mark (written first) | Result | |
|---|---|---|
| value and cost equal the independent computation | 750 of 750 cases (mark: 100%) | PASS |
| fast | 95th percentile 0.484 s, slowest 0.923 s (mark: at most 2.0 s) | PASS |

**2 of 2 marks passed.** The invariants (no negative value, no rates means no cost, the smaller scope never larger) held in 750 of 750 cases (reported).

Reported, not marked: the largest value at cost behind one vendor has a median of 6,064 per factory and day (at most 151,476).

**Read it with care:** this proves the arithmetic is exact. It does not prove what a delay would really cost: customer orders have no price, so the value is AT COST, and the penalty and carrying rates are the user's, not the app's.