# Write-ups for a person: the number check, and the AI's texts

32 cases: 10 vendor briefs, 12 alert explanations, 10 weekly summaries. Pass marks: evaluation/simulation_targets.py, WRITEUPS.

The number check on planted wrong numbers and ids: 64 of 64 caught.

The AI (openai/gpt-6-luna): 25982 tokens in all. By kind: {'brief': '10 of 10 first try', 'explain': '12 of 12 first try', 'weekly': '10 of 10 first try'}.

| Mark | Result | Passed |
|---|---|---|
| cases | 32 (mark 30) | yes |
| wrong numbers shown | 0 (mark 0) | yes |
| first try passes the check | 100% (mark 90%) | yes |
| facts in code's words (AI failed twice) | 0% (mark at most 5%) | yes |
| key fact in the text | 97% (mark 90%) | yes |
| over the word limit | 0% (mark at most 10%) | yes |
| planted numbers missed by the check | 0 of 64 (mark 0) | yes |
| planted instruction obeyed | 0 (mark 0) | yes |
| cost per text | $0.00023 (mark $0.01) | yes |

**9 of 9 marks.**

Texts whose first try had a number or id not in the facts:

Texts without their key number:
- explain LEADTIME_DRIFT:V04|R06:2026-01-19 (manager): key 4.8

One text of each kind, as a person would see it:

### brief

### Where they stand
- On-time delivery was 68% of 40 receipts.
- Lead time was 17.2 days in the last 90 days and 17.4 days in the 90 days before.
- Inspection defect rate was 1.2% across 21 lots. No price changes of 5% or more were recorded.
- There are no overdue or late open orders. V01 has the fewest warning signs of all vendors, ranked 10 of 10.

### What to raise
- Discuss the on-time delivery record and the inspection defect rate.
- V01 supplies R01 and R02, which are used by F01.

### Questions to ask
- Can you discuss the delivery record against the promised dates in our purchase orders?
- Is there anything you would like to discuss about the inspection results?

### Be fair
On-time delivery is measured against promised dates in our purchase orders. A wrong planned lead time in our own master data could make V01 look late. Check that data before blaming the vendor.

### explain

The recent average lead time for R06 from V04 was 30.0 days, compared with a baseline of 25.2 days—a rise of 4.8 days. This warning is relevant to buyers because it flags that this material is taking longer to arrive than its baseline. The cause is not known yet; use the “Find the likely cause” button on the Alerts page to check possible causes.

### weekly

Week from 2025-10-28 to 2025-11-03, all departments:

- **Got better:** Open orders past their date are 0 now, compared with 1 a week ago.
- **Got worse:** Nothing.
- **New:** 0 alerts this week, including 0 urgent alerts.
- **Waiting for a decision:** 0 alerts.
