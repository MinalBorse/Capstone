# Run record: vendor_risk_eval (2026-11-25 16:09:35 UTC)

- Mode: full
- Model: none
- Commit: unknown
- Verdict: 2 of 3 marks passed
- Official report replaced: yes

---

### Tuning factories (10 factories, 81 cases)

| Ordering | Affected vendors found in the top 3 |
|---|---|
| risk ranking | 62.4% |
| on-time share (baseline) | 37.0% |
| mean lateness (baseline) | 46.9% |
| lateness alone | 46.9% |
| lead_time_shift alone | 59.9% |
| defect_rate alone | 35.8% |
| price_jump alone | 52.5% |
| overdue_orders alone | 48.8% |
| chance (3 of 10) | 30.0% |

By kind of incident (the share of affected vendors found in the top 3, and how many):

| Incident | risk ranking | on-time share |
|---|---|---|
| lead-time drift | 88% of 40 | 62% of 40 |
| price jump | 39% of 28 | 18% of 28 |
| scrap spike | 44% of 16 | 0% of 16 |

### Confirmation factories, judged once (15 factories, 125 cases)

| Ordering | Affected vendors found in the top 3 |
|---|---|
| risk ranking | 52.4% |
| on-time share (baseline) | 30.4% |
| mean lateness (baseline) | 39.2% |
| lateness alone | 39.2% |
| lead_time_shift alone | 45.6% |
| defect_rate alone | 36.8% |
| price_jump alone | 55.6% |
| overdue_orders alone | 48.4% |
| chance (3 of 10) | 30.0% |

By kind of incident (the share of affected vendors found in the top 3, and how many):

| Incident | risk ranking | on-time share |
|---|---|---|
| lead-time drift | 80% of 59 | 52% of 59 |
| price jump | 28% of 43 | 12% of 43 |
| scrap spike | 30% of 27 | 11% of 27 |

| Pass mark (written first) | Result | |
|---|---|---|
| recall at 3 of the risk ranking | 52.4% (mark: at least 60%) | FAIL |
| gain over the on-time share ordering | +22.0 points (mark: at least 15) | PASS |
| speed for all vendors of one factory | slowest 0.141 s (mark: at most 1.0 s) | PASS |

**2 of 3 marks passed.**

**Read it with care:** an affected vendor is one with a planted incident in the answer key. The ranking orders vendors by warning signs; it does not say whose fault anything is, and a vendor can look late because of a wrong planned lead time in our own data.