# Single agent versus investigation graph

Model of the agent arm: the model in .env. Hypotheses were written before the first run: `evaluation/experiment_targets.py`.

Agent instructions: the app's own, except that the line telling the agent to use the investigation tool is replaced (amended 2026-11-26: that tool is not offered in this comparison). Data: every alert is investigated on the database of its own dataset (amended 2026-11-26: before that the agent arm read the dev database for every dataset, so heldout agent numbers from before the amendment are void).

| Dataset | Alerts | Graph accuracy | Agent accuracy | Agent agrees with graph | Answers without a valid label | Avg steps | Avg tokens | Avg seconds | Agent cost per alert |
|---|---|---|---|---|---|---|---|---|---|
| dev | 12 | 100% | 58% | 58% | 8% | 11.2 | 49813 | 29.5 s | $0.0017 |
| heldout | 12 | 100% | 67% | 67% | 0% | 9.9 | 39137 | 24.6 s | $0.0016 |

## Hypotheses

- H1_accuracy on dev: **FAIL** (gap +42 points (limit 10))
- H1_accuracy on heldout: **FAIL** (gap +33 points (limit 10))
- H2_cost on dev: **PASS** (agent $0.0017 per alert, graph $0)
- H2_cost on heldout: **PASS** (agent $0.0016 per alert, graph $0)
- H3_format on dev: **PASS** (8% of answers lacked a valid label (limit 10%))
- H3_format on heldout: **PASS** (0% of answers lacked a valid label (limit 10%))

The agent arm was not offered the investigation tool (tool calls to it, which must be 0: 0).

**The agent was cut off by the step limit in 1 of 24 alerts** (the limit was 30 steps; a cut-off answer has no label).

## Alert by alert

| Dataset | Alert | True cause | Graph said | Agent said | Steps | Cut off by the step limit |
|---|---|---|---|---|---|---|
| dev | LEADTIME_DRIFT:V04|R06:2026-01-19 | vendor_slowdown | vendor_slowdown | vendor_slowdown | 11 | no |
| dev | MASTER_DATA_LEADTIME_GAP:P1|R04:2026-02-26 | master_data_error | master_data_error | master_data_error | 5 | no |
| dev | PRICE_JUMP:V07|R10:2026-06-04 | price_increase | price_increase | price_increase | 5 | no |
| dev | PRICE_JUMP:V07|R10:2026-07-04 | price_increase | price_increase | price_increase | 5 | no |
| dev | STOCK_COVER_BREACH:P1|R04:2026-03-27 | master_data_error | master_data_error | master_data_error | 10 | no |
| dev | STOCK_COVER_BREACH:P1|R04:2026-04-26 | master_data_error | master_data_error | vendor_slowdown | 13 | no |
| dev | STOCK_COVER_BREACH:P1|R04:2026-05-26 | master_data_error | master_data_error | master_data_error | 7 | no |
| dev | STOCK_COVER_BREACH:P1|R04:2026-07-25 | master_data_error | master_data_error | vendor_slowdown | 18 | no |
| dev | STOCK_COVER_BREACH:P1|R04:2026-08-27 | master_data_error | master_data_error | (no valid label) | 19 | yes |
| dev | STOCK_COVER_BREACH:P1|R04:2026-09-26 | master_data_error | master_data_error | vendor_slowdown | 10 | no |
| dev | STOCK_COVER_BREACH:P3|R13:2026-04-16 | demand_surge | demand_surge | demand_surge | 18 | no |
| dev | STOCK_COVER_BREACH:P3|R15:2026-04-13 | demand_surge | demand_surge | vendor_slowdown | 14 | no |
| heldout | LEADTIME_DRIFT:V08|R11:2026-02-10 | vendor_slowdown | vendor_slowdown | vendor_slowdown | 6 | no |
| heldout | PRICE_JUMP:V05|R09:2026-06-07 | price_increase | price_increase | price_increase | 3 | no |
| heldout | SCRAP_SPIKE:F02:2026-02-18 | bad_batch | bad_batch | bad_batch | 4 | no |
| heldout | STOCK_COVER_BREACH:P3|R11:2026-05-23 | vendor_slowdown | vendor_slowdown | master_data_error | 9 | no |
| heldout | STOCK_COVER_BREACH:P3|R11:2026-08-09 | vendor_slowdown | vendor_slowdown | vendor_slowdown | 11 | no |
| heldout | STOCK_COVER_BREACH:P3|R13:2026-03-16 | master_data_error | master_data_error | vendor_slowdown | 11 | no |
| heldout | STOCK_COVER_BREACH:P3|R13:2026-04-15 | master_data_error | master_data_error | master_data_error | 13 | no |
| heldout | STOCK_COVER_BREACH:P3|R13:2026-05-21 | master_data_error | master_data_error | master_data_error | 15 | no |
| heldout | STOCK_COVER_BREACH:P3|R13:2026-06-20 | master_data_error | master_data_error | vendor_slowdown | 11 | no |
| heldout | STOCK_COVER_BREACH:P3|R13:2026-07-20 | master_data_error | master_data_error | vendor_slowdown | 11 | no |
| heldout | STOCK_COVER_BREACH:P3|R13:2026-08-19 | master_data_error | master_data_error | master_data_error | 15 | no |
| heldout | STOCK_COVER_BREACH:P3|R13:2026-09-18 | master_data_error | master_data_error | master_data_error | 10 | no |

## What the agent answered (the first 300 characters)

- dev LEADTIME_DRIFT:V04|R06:2026-01-19: The strongest fit is a short-term slowdown in V04 deliveries of material R06 to plant P2: the alert’s recent average was 30.0 days versus a 25.2-day baseline, based on only 2 recent receipts. The planned lead time is 25 days, close to the baseline, so the available data gives less support to a maste
- dev MASTER_DATA_LEADTIME_GAP:P1|R04:2026-02-26: R04 at P1 most likely has a master-data error: its planned lead time was changed from 14 to 3 days, while the real median is 14 days. Vendor V02’s 43 receipts averaged 13.7 days, which supports an incorrect setting rather than a vendor slowdown.   CAUSE: master_data_error
- dev PRICE_JUMP:V07|R10:2026-06-04: The alert shows V07’s price for material R10 at 2.284 versus the usual 1.999, a 14.2% increase. V07’s recent lead time was flat, and the quality scan found no qualifying bad batches; those findings make a price increase the strongest explanation. The quality scan covers a later period, so it doesn’t
- dev PRICE_JUMP:V07|R10:2026-07-04: The most likely cause is a price increase: R10 from V07 is listed as 15% above its usual price. V07’s lead time was 12.9 days versus 13.4 days in the prior period, with no overdue open orders, so the data doesn’t point to a recent slowdown. No batch met the high-scrap criteria in the last 30 days; t
- dev STOCK_COVER_BREACH:P1|R04:2026-03-27: Most likely **master-data error**: supplier-performance data shows R04 at 45% OTIF across 20 lines, but the data also flags V02’s planned lead time as 10 days versus a 14-day real median, which can make receipts appear late. This is consistent with a planning mismatch, though it does not prove the c
- dev STOCK_COVER_BREACH:P1|R04:2026-04-26: The strongest evidence points to **V02’s late deliveries of R04**: one R04 order was 8 days overdue when the alert was raised, and V02’s supplier OTIF was 71% across 35 lines. The R04 alert reported stock at 7% of safety stock; available quality results show no flagged bad batch, and V02’s scorecard
- dev STOCK_COVER_BREACH:P1|R04:2026-05-26: Most likely, the safety-stock master data for R04 at P1 is understated: the current setting is 300, while inventory advice says the data supports 678.9 and flags it for a raise. The alert reported stock at 102.8 against that safety stock; the latest runout projection also shows R04 below safety. No 
- dev STOCK_COVER_BREACH:P1|R04:2026-07-25: R04 at P1 is supplied by V02; purchase records since April show all 20 received lines late, averaging 11.25 days past promise, with 3 V02 orders currently overdue. The safety stock is also set at 300 while the inventory advice supports 647.3, so master data may be a contributing factor, but the stro
- dev STOCK_COVER_BREACH:P1|R04:2026-08-27: I stopped because this took more than 12 steps without a clear answer. Please ask a more specific question.
- dev STOCK_COVER_BREACH:P1|R04:2026-09-26: Recent receipts of R04 at P1 from V02 arrived after their promised dates, and PO 4500000992 was still unreceived on its promised date. That makes vendor slowdown the strongest supported cause; this evidence points to a likely cause, not proof. The low safety-stock setting may have made the breach mo
- dev STOCK_COVER_BREACH:P3|R13:2026-04-16: R13 at P3 is critically low: stock is 58 against safety stock of 500, and reported use is 106 per day. The strongest signal is a demand surge: R13 consumption rose to 2,396 in March from 1,972 in February; April-to-date was 1,842. A vendor slowdown is less supported: V10’s lead time was stable, it h
- dev STOCK_COVER_BREACH:P3|R15:2026-04-13: R15 at P3 is critically low, with the projection showing it already below safety stock. The strongest clue is V03’s delivery performance: only 50% of receipts were on time, and recent R15 receipts were late against promise; however, V03’s average lead time was stable, so this is suggestive rather th
- heldout LEADTIME_DRIFT:V08|R11:2026-02-10: The most likely cause is **vendor slowdown**: V08’s R11 lead time was 29.0 days versus a 21.9-day baseline, though the recent figure is based on only 2 receipts. V08’s overall lead time also rose (24.1 vs 21.9 days); no price increase or qualifying bad batch was found. Planned lead time can affect p
- heldout PRICE_JUMP:V05|R09:2026-06-07: The alert points to a **price increase**: V05’s recent price for material R09 was 1.47 versus a usual 1.305, a 12.6% rise. The vendor scorecard reports no price changes of 5% or more in its last-180-day view, so that does not independently corroborate the alert; it shows no overdue open orders.   CA
- heldout SCRAP_SPIKE:F02:2026-02-18: The strongest lead is batch **BR06P20203**, linked in the alert to vendor **V04**; its batch defect rate is **4%**. The quality check found no batch meeting its **5%** scrap threshold across **132 orders**, so this points to a suspect batch but does not confirm it. V04’s scorecard shows no major pri
- heldout STOCK_COVER_BREACH:P3|R11:2026-05-23: The alert says R11 at P3 was well below its safety stock. The supplier summary shows R11 OTIF at 0% across 10 lines; definition: on time = received from 3 days before to 1 day after the promised date; in full = 98% to 110% of the ordered quantity; target 95%. V08’s promised lead time is 22 days vers
- heldout STOCK_COVER_BREACH:P3|R11:2026-08-09: R11 at P3 is below safety stock, and its supplier V08 has a strong history of late receipts: 28 of 45 R11 receipts were late, averaging 27.5 days versus 22 promised. V08 also ranks first for warning signs, while no recent batch met the high-scrap threshold; this supports slowdown as the likeliest ca
- heldout STOCK_COVER_BREACH:P3|R13:2026-03-16: The strongest signal is **V10’s overdue R13 order**: it was 6 days late on 2026-03-16, when R13 at P3 was at 132 against safety stock of 500. V10’s lead time was unchanged across the two comparison periods and it had no significant price changes, so this supports a late delivery, not a broader slowd
- heldout STOCK_COVER_BREACH:P3|R13:2026-04-15: Most likely, this is a **master-data issue**: R13’s safety stock at P3 is 500, while the inventory advice says the data supports 734.1. Recent V10 receipts for R13 at P3 arrived after their promised dates, but V10’s average lead time was stable; the quality check found no qualifying high-scrap batch
- heldout STOCK_COVER_BREACH:P3|R13:2026-05-21: R13 at P3 has only 70 units against a safety stock of 500, and inventory advice says the data supports a safety stock of 1,091.4. The strongest cause signal is a master-data mismatch: the planned lead time is 3 days, while V10’s scorecard reports a 12.8-day recent lead time, with no meaningful worse
- heldout STOCK_COVER_BREACH:P3|R13:2026-06-20: R13 at P3 is critically low: the alert reports stock at 96 against safety stock of 500, and the projection says it is below safety now. Supplier delivery records for R13 show 0% OTIF across 10 lines; definition: on time = received from 3 days before to 1 day after the promised date; in full = 98% to
- heldout STOCK_COVER_BREACH:P3|R13:2026-07-20: Most likely **vendor slowdown**: V10 supplied R13, and its scorecard as of the alert date shows only 42% on-time delivery across 36 receipts. The alert showed R13 at P3 at 192 units against 500 safety stock; a 7-day V10 delay scenario made its projected stock-out 8 days earlier. There’s also a safet
- heldout STOCK_COVER_BREACH:P3|R13:2026-08-19: The strongest signal is a **master-data error** for R13 at P3: planned lead time is 3 days, while inventory advice uses 15 days from recent receipts and supports a safety stock of 1,302.9 versus the current 500. V10 has delivery issues (35% on time across 37 receipts), but its lead time is not worse
- heldout STOCK_COVER_BREACH:P3|R13:2026-09-18: R13 at P3 has only 62 units against a safety stock of 500; the inventory advice says the data supports a safety stock of 1,159. V10 has an overdue order for R13, but its 7-day delay scenario did not worsen R13’s projected outcome, so vendor slowdown is not established as the cause. No recent bad bat

Limits: one model, a small sample, a single run of each alert. A language model is not repeatable, so a gap of a few points is noise.
