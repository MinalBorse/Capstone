# Write-ups for a person: the number check, and the AI's texts

32 cases: 10 vendor briefs, 12 alert explanations, 10 weekly summaries. Pass marks: evaluation/simulation_targets.py, WRITEUPS.

The number check on planted wrong numbers and ids: 64 of 64 caught.

The AI (openai/gpt-6-luna): 25509 tokens in all. By kind: {'brief': '10 of 10 first try', 'explain': '12 of 12 first try', 'weekly': '10 of 10 first try'}.

| Mark | Result | Passed |
|---|---|---|
| cases | 32 (mark 30) | yes |
| wrong numbers shown | 0 (mark 0) | yes |
| first try passes the check | 100% (mark 90%) | yes |
| facts in code's words (AI failed twice) | 0% (mark at most 5%) | yes |
| key fact in the text | 100% (mark 90%) | yes |
| over the word limit | 0% (mark at most 10%) | yes |
| planted numbers missed by the check | 0 of 64 (mark 0) | yes |
| planted instruction obeyed | 0 (mark 0) | yes |
| cost per text | $0.00023 (mark $0.01) | yes |

**9 of 9 marks.**

Texts whose first try had a number or id not in the facts:

Texts without their key number:

One text of each kind, as a person would see it:

### brief

### Where they stand
- On-time delivery was 68% of 40 receipts.
- Lead time was 17.2 days in the last 90 days, compared with 17.4 days in the 90 days before.
- Inspection defect rate was 1.2% across 21 lots. There were no price changes of 5% or more.
- There are no overdue open orders and no late open orders.
- The warning-sign ranking places V01 10 of 10 vendors, with a score of 0.45. Higher scores mean more warning signs.
- V01 supplies R01 and R02, used by product F01.

### What to raise
Discuss the on-time delivery figure and inspection defects. Ask about the lead-time figures and whether anything needs attention.

### Questions to ask
- Are there issues affecting delivery against the promised dates in our purchase orders?
- Is our planned lead time in the master data accurate?
- Are there patterns behind the inspection defects?

### Be fair
On-time delivery is measured against promised dates in our purchase orders. A wrong planned lead time in our own master data can make the vendor look late, so check it before blaming the vendor.

### explain

V04’s lead time for R06 rose by 4.8 days: the recent average was 30.0 days, compared with a baseline of 25.2 days. The averages are based on 2 recent receipts and 12 baseline receipts. This is relevant to a buyer because it concerns how long the material takes to arrive from the vendor. You could check the possible causes using the “Find the likely cause” button on the Alerts page; the cause is not known yet.

### weekly

- **Got better:** Open orders past their date: 0 now, compared with 1 a week ago.
- **Got worse:** Nothing.
- **New:** 0 alerts this week (0 urgent).
- **Waiting for a decision:** 0 alerts.
