# Single agent versus investigation graph

Model of the agent arm: the model in .env. Hypotheses were written before the first run: `evaluation/experiment_targets.py`.

Agent instructions: the app's own, except that the line telling the agent to use the investigation tool is replaced (amended 2026-11-26: that tool is not offered in this comparison). Data: every alert is investigated on the database of its own dataset (amended 2026-11-26: before that the agent arm read the dev database for every dataset, so heldout agent numbers from before the amendment are void).

| Dataset | Alerts | Graph accuracy | Agent accuracy | Agent agrees with graph | Answers without a valid label | Avg steps | Avg tokens | Avg seconds | Agent cost per alert |
|---|---|---|---|---|---|---|---|---|---|
| dev | 12 | 100% | 33% | 33% | 25% | 9.8 | 30663 | 19.1 s | $0.0013 |
| heldout | 12 | 100% | 33% | 33% | 33% | 9.2 | 29383 | 21.1 s | $0.0012 |

## Hypotheses

- H1_accuracy on dev: **FAIL** (gap +67 points (limit 10))
- H1_accuracy on heldout: **FAIL** (gap +67 points (limit 10))
- H2_cost on dev: **PASS** (agent $0.0013 per alert, graph $0)
- H2_cost on heldout: **PASS** (agent $0.0012 per alert, graph $0)
- H3_format on dev: **FAIL** (25% of answers lacked a valid label (limit 10%))
- H3_format on heldout: **FAIL** (33% of answers lacked a valid label (limit 10%))

The agent arm was not offered the investigation tool (tool calls to it, which must be 0: 0).

**The agent was cut off by the step limit in 7 of 24 alerts** (the limit was 12 steps; a cut-off answer has no label).

## Alert by alert

| Dataset | Alert | True cause | Graph said | Agent said | Steps | Cut off by the step limit |
|---|---|---|---|---|---|---|
| dev | LEADTIME_DRIFT:V04|R06:2026-01-19 | vendor_slowdown | vendor_slowdown | (no valid label) | 9 | yes |
| dev | MASTER_DATA_LEADTIME_GAP:P1|R04:2026-02-26 | master_data_error | master_data_error | master_data_error | 2 | no |
| dev | PRICE_JUMP:V07|R10:2026-06-04 | price_increase | price_increase | price_increase | 6 | no |
| dev | PRICE_JUMP:V07|R10:2026-07-04 | price_increase | price_increase | price_increase | 5 | no |
| dev | STOCK_COVER_BREACH:P1|R04:2026-03-27 | master_data_error | master_data_error | (no valid label) | 12 | yes |
| dev | STOCK_COVER_BREACH:P1|R04:2026-04-26 | master_data_error | master_data_error | vendor_slowdown | 12 | no |
| dev | STOCK_COVER_BREACH:P1|R04:2026-05-26 | master_data_error | master_data_error | vendor_slowdown | 11 | no |
| dev | STOCK_COVER_BREACH:P1|R04:2026-07-25 | master_data_error | master_data_error | master_data_error | 11 | no |
| dev | STOCK_COVER_BREACH:P1|R04:2026-08-27 | master_data_error | master_data_error | vendor_slowdown | 11 | no |
| dev | STOCK_COVER_BREACH:P1|R04:2026-09-26 | master_data_error | master_data_error | vendor_slowdown | 14 | no |
| dev | STOCK_COVER_BREACH:P3|R13:2026-04-16 | demand_surge | demand_surge | vendor_slowdown | 11 | no |
| dev | STOCK_COVER_BREACH:P3|R15:2026-04-13 | demand_surge | demand_surge | (no valid label) | 13 | yes |
| heldout | LEADTIME_DRIFT:V08|R11:2026-02-10 | vendor_slowdown | vendor_slowdown | vendor_slowdown | 6 | no |
| heldout | PRICE_JUMP:V05|R09:2026-06-07 | price_increase | price_increase | price_increase | 5 | no |
| heldout | SCRAP_SPIKE:F02:2026-02-18 | bad_batch | bad_batch | bad_batch | 5 | no |
| heldout | STOCK_COVER_BREACH:P3|R11:2026-05-23 | vendor_slowdown | vendor_slowdown | (no valid label) | 10 | yes |
| heldout | STOCK_COVER_BREACH:P3|R11:2026-08-09 | vendor_slowdown | vendor_slowdown | vendor_slowdown | 10 | no |
| heldout | STOCK_COVER_BREACH:P3|R13:2026-03-16 | master_data_error | master_data_error | (no valid label) | 12 | yes |
| heldout | STOCK_COVER_BREACH:P3|R13:2026-04-15 | master_data_error | master_data_error | (no valid label) | 10 | yes |
| heldout | STOCK_COVER_BREACH:P3|R13:2026-05-21 | master_data_error | master_data_error | vendor_slowdown | 8 | no |
| heldout | STOCK_COVER_BREACH:P3|R13:2026-06-20 | master_data_error | master_data_error | vendor_slowdown | 10 | no |
| heldout | STOCK_COVER_BREACH:P3|R13:2026-07-20 | master_data_error | master_data_error | (no valid label) | 12 | yes |
| heldout | STOCK_COVER_BREACH:P3|R13:2026-08-19 | master_data_error | master_data_error | vendor_slowdown | 13 | no |
| heldout | STOCK_COVER_BREACH:P3|R13:2026-09-18 | master_data_error | master_data_error | vendor_slowdown | 10 | no |

## What the agent answered (the first 300 characters)

- dev LEADTIME_DRIFT:V04|R06:2026-01-19: I stopped because this took more than 12 steps without a clear answer. Please ask a more specific question.
- dev MASTER_DATA_LEADTIME_GAP:P1|R04:2026-02-26: The alert’s evidence shows R04 at plant P1 was changed to a planned lead time of 3 days, while its real median is 14 days. This points to an incorrect master-data setting, not a demonstrated vendor slowdown.  CAUSE: master_data_error
- dev PRICE_JUMP:V07|R10:2026-06-04: The most likely cause is a price increase: the alert reports V07’s R10 price at 14% above its usual price. V07’s lead time was essentially unchanged, it had no overdue open orders, and no qualifying high-scrap batch was found, so those alternatives are not supported by the data. The tools identify t
- dev PRICE_JUMP:V07|R10:2026-07-04: The strongest evidence points to a **price increase**: V07’s scorecard confirms R10 is up 15%, matching the alert. V07’s lead time was 12.9 days recently versus 13.4 days before, and no batch met the high-scrap threshold in the last 30 days. The tools don’t establish whether demand or master data co
- dev STOCK_COVER_BREACH:P1|R04:2026-03-27: I stopped because this took more than 12 steps without a clear answer. Please ask a more specific question.
- dev STOCK_COVER_BREACH:P1|R04:2026-04-26: R04 at P1 is critically low, and V02 has an overdue R04 order; prior V02 R04 receipts were also late, making vendor slowdown the strongest lead. However, the 8-day delay scenario did not worsen the projected R04-at-P1 stock outcome, so the tools do not establish that the vendor caused this breach. T
- dev STOCK_COVER_BREACH:P1|R04:2026-05-26: R04 at P1’s low stock is most consistent with **V02 vendor slowdown**: repeated R04 receipts from V02 were 9–12 days late, including one received 11 days late on May 26. V02’s scorecard also reports 63% on-time delivery across 68 receipts, with no price changes of 5% or more; no high-scrap batches w
- dev STOCK_COVER_BREACH:P1|R04:2026-07-25: The strongest evidence points to a **master-data error**: R04’s safety stock at P1 is 300, while the inventory advice says the data supports 647.3 based on usage and lead time. V02 is a contributing risk—its overdue orders include R04 and its on-time delivery is 53% of 75 receipts—but the 7-day dela
- dev STOCK_COVER_BREACH:P1|R04:2026-08-27: The strongest signal is unreliable delivery of R04 from V02: R04 supplier OTIF was 43% across 21 lines, and multiple past R04 receipts were 9–13 days late; one V02 R04 order was also overdue. V02’s scorecard shows only a slight lead-time increase, so the evidence points to repeated lateness rather t
- dev STOCK_COVER_BREACH:P1|R04:2026-09-26: The strongest evidence points to **V02’s repeated late deliveries of R04**: recent R04 receipts were 11–13 days late, and one V02 order for R04 is currently overdue. V02’s lead-time trend is not worsening, so this supports repeated lateness against promised dates—not a clear recent slowdown trend. R
- dev STOCK_COVER_BREACH:P3|R13:2026-04-16: R13 at P3 is critically low: stock is 58 against safety stock of 500 (12% reported). Supplier OTIF for R13 was 75% across 8 lines; definition: on time = received from 3 days before to 1 day after the promised date; in full = 98% to 110% of the ordered quantity; target 95%. No high-scrap batch or saf
- dev STOCK_COVER_BREACH:P3|R15:2026-04-13: I stopped because this took more than 12 steps without a clear answer. Please ask a more specific question.
- heldout LEADTIME_DRIFT:V08|R11:2026-02-10: Most likely cause: **vendor_slowdown**—the alert shows R11’s average lead time from V08 rose by 7.1 days, based on only 2 recent receipts. V08’s supplier OTIF was 57% across 7 lines, too few to trust; definition: on time = received from 3 days before to 1 day after the promised date; in full = 98% t
- heldout PRICE_JUMP:V05|R09:2026-06-07: The most likely cause is a **price increase** for material R09 from vendor V05: the alert reports the recent price 13% above its usual price, and the vendor scorecard confirms the change. The scorecard shows little lead-time change, no overdue open orders, and no defect data; the quality check found
- heldout SCRAP_SPIKE:F02:2026-02-18: The strongest clue is suspect batch **BR06P20203**: the alert links it to F02’s scrap spike and reports a 4% batch defect rate. The quality view found no batch meeting its 5% high-scrap threshold, so this points to a batch but does not prove it caused the spike. Vendor V04 has no recent price increa
- heldout STOCK_COVER_BREACH:P3|R11:2026-05-23: I stopped because this took more than 12 steps without a clear answer. Please ask a more specific question.
- heldout STOCK_COVER_BREACH:P3|R11:2026-08-09: V08 is the strongest likely cause: it supplies R11 and recorded 0% on-time delivery across 18 receipts, with lead time rising from 30.6 to 31.8 days. A 10-day delay scenario for V08 makes R11’s projected stock-out 30 days earlier, though this is a what-if, not a forecast. There are no overdue open o
- heldout STOCK_COVER_BREACH:P3|R13:2026-03-16: I stopped because this took more than 12 steps without a clear answer. Please ask a more specific question.
- heldout STOCK_COVER_BREACH:P3|R13:2026-04-15: I stopped because this took more than 12 steps without a clear answer. Please ask a more specific question.
- heldout STOCK_COVER_BREACH:P3|R13:2026-05-21: Most likely cause: **vendor slowdown**. V10 has an overdue order for R13, 6 days late, and its on-time delivery is 50% across 32 receipts; however, its recent lead time is stable, so this points to a specific delay rather than a broad slowdown. No qualifying bad batch was found; separately, R13’s sa
- heldout STOCK_COVER_BREACH:P3|R13:2026-06-20: R13 at P3 is the clearest exposure: the stock alert coincides with a V10 purchase order for R13 that is 8 days overdue; V10 supplies R13. V10’s on-time delivery is 46% across 33 receipts, though its recent lead time is stable, so this supports a late-delivery explanation but does not prove causation
- heldout STOCK_COVER_BREACH:P3|R13:2026-07-20: I stopped because this took more than 12 steps without a clear answer. Please ask a more specific question.
- heldout STOCK_COVER_BREACH:P3|R13:2026-08-19: Most likely cause is **vendor slowdown**: V10 supplies R13, and has 2 overdue open orders for R13, with the worst 12 days late; its on-time delivery is 35% of 37 receipts. V10’s recent lead time has not lengthened and its scorecard shows no price increase of 5% or more; no qualifying bad batch was f
- heldout STOCK_COVER_BREACH:P3|R13:2026-09-18: Most likely **vendor_slowdown**: R13 at P3 has 62 stock against 500 safety stock, and R13 supplier OTIF was 0% across 10 lines; V10 has an overdue R13 order. Supplier delivery definition: on time = received from 3 days before to 1 day after the promised date; in full = 98% to 110% of the ordered qua

Limits: one model, a small sample, a single run of each alert. A language model is not repeatable, so a gap of a few points is noise.
