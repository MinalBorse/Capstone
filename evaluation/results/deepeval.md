### An AI judge (DeepEval): `openai/gpt-6-luna` answers, `~google/gemini-flash-latest` judges

**21 of 21 answers judged.** Faithfulness 0.69 on average, answer relevancy 0.85 on average (both from 0 to 1).

The judge's evidence: the tool results AND the assistant's own instructions and tool descriptions (amended 2026-11-27, after the first official run gave the judge the tool results only).

| Case | Asks | Question | Tools used | Faithfulness | Relevancy | Note |
|---|---|---|---|---|---|---|
| TM-01 | Purchasing steward | Which vendors need attention first? | get_vendor_ranking | 0.83 | 0.89 | - |
| TM-02 | Purchasing steward | Which purchase orders are overdue? | list_overdue_orders | 1.00 | 0.83 | - |
| TM-03 | Purchasing steward | Show me the scorecard of vendor V04. | get_vendor_scorecard | 0.75 | 1.00 | - |
| TM-04 | Purchasing steward | Which products depend on vendor V04? | get_impact_chain | 0.67 | 0.50 | - |
| TM-05 | Purchasing steward | Which production batches look bad, and from which vendor? | get_quality_view | 0.67 | 0.80 | - |
| TM-06 | Purchasing steward | How is the on-time delivery of our suppliers? | delivery_summary | 1.00 | 0.83 | - |
| TM-07 | Purchasing steward | What is wrong right now? | get_alert_details, list_open_alerts | 0.75 | 0.88 | - |
| TM-08 | Purchasing steward | What should I look at today? | get_daily_briefing | 0.80 | 1.00 | - |
| TM-09 | Purchasing steward | What does OTIF mean? | search_glossary | 1.00 | 1.00 | - |
| TM-10 | Purchasing steward | Explain why the cost of F03 changed between 2026-04 and 2026-08. | explain_cost_change | 1.00 | 0.83 | - |
| TM-11 | Logistics analyst | Which stocks will run low in the next few weeks? | get_runout_dates | 0.88 | 0.88 | - |
| TM-12 | Logistics analyst | Is our safety stock set right? | get_inventory_advice | 1.00 | 0.89 | - |
| TM-13 | Logistics analyst | Which customers depend on vendor V04? | get_impact_chain | 0.75 | 0.67 | - |
| TM-14 | Logistics manager | What could a 7 day delay of vendor V04 cost? | estimate_delay_cost | 0.00 | 1.00 | - |
| TM-15 | Logistics analyst | Which customers should hear from us about their orders? | draft_customer_notice | 0.33 | 1.00 | - |
| TM-16 | Logistics analyst | Is a carrier or a customer causing trouble? | get_logistics_alerts | 0.33 | 0.75 | - |
| TM-17 | Logistics analyst | How is our on-time delivery to customers? | delivery_summary | 1.00 | 1.00 | - |
| TM-18 | Production analyst | Is the material ready for the production orders that start soon? | get_readiness | 0.33 | 1.00 | - |
| TM-19 | Production analyst | Are there bad production batches? | get_quality_view | 1.00 | 0.75 | - |
| TM-20 | Production analyst | What should I look at today? | get_daily_briefing | 0.50 | 0.60 | - |
| TM-21 | Production analyst | Explain the cost change of F03 from 2026-01 to 2026-02. | explain_cost_change | 0.00 | 0.75 | - |

**Answers below 0.7, with the judge's own reason** (a reason is the judge's opinion, not a fact):

- TM-04 faithfulness 0.67: The score is 0.67 because the actual output makes unsupported claims about whether the data exclusively shows product dependency or excludes customer and stock information, which is left ambiguous in the retrieval context.
- TM-04 relevancy 0.50: The score is 0.50 because while the response partially addresses which products depend on vendor V04, it is weighed down by irrelevant details about product F02's material count, unnecessary mentions of missing stock or customer data, and conversational filler.
- TM-05 faithfulness 0.67: The score is 0.67 because while the retrieval context confirms that no batch had a scrap rate of 5% or more, the output references an identified linked vendor, which is not mentioned in the context.
- TM-13 relevancy 0.67: The score is 0.67 because while the response correctly addresses which customers depend on vendor V04, it includes irrelevant details regarding material safety stock breach timing and conversational filler offering further details.
- TM-14 faithfulness 0.00: The score is 0.00 because the actual output unsupported claims that a seven-day delay exposes open customer orders, speculates on whether this delay is an upper-bound scenario versus a forecast, and incorporates unmentioned details regarding the cost of waiting, penalty rates, and carrying rates.
- TM-15 faithfulness 0.33: The score is 0.33 because the output assumes that no orders are currently delayed without explicit context confirmation, and it adds unsupported details claiming that draft notices must be reviewed, modified, and manually sent by a person.
- TM-16 faithfulness 0.33: The score is 0.33 because the actual output makes unsubstantiated claims about the three logistics rules indicating where to look rather than why, and incorrectly assumes the AI can check other logistics risks if requested, neither of which is supported by the context.
- TM-18 faithfulness 0.33: The score is 0.33 because the output makes unsupported claims about assessing production orders for material readiness and the AI's ability to check a later time window upon request.
- TM-20 faithfulness 0.50: The score is 0.50 because the output claims that the Production briefing is merely a guide on where to look first and does not make decisions, which is unsupported by the context.
- TM-20 relevancy 0.60: The score is 0.60 because while the response provides some relevant suggestions for what to look at today, it includes irrelevant content such as a general disclaimer about the briefing tool and a conversational follow-up offer.
- TM-21 faithfulness 0.00: The score is 0.00 because the actual output discusses product F03's cost breakdown analysis and the AI's inability to retrieve it, while also mentioning readiness and quality as examples of Production views, none of which are supported by the retrieval context.

**Is the judge itself reliable? The controls:**

| From | Faithfulness, untouched | Faithfulness, with a false claim planted | Caught? (the score fell) | The judge's reason names the planted claim | Relevancy of an off-topic answer | Caught? |
|---|---|---|---|---|---|---|
| TM-01 | 0.83 | 0.71 | yes | yes | 0.00 | yes |
| TM-02 | 1.00 | 0.75 | yes | yes | 0.00 | yes |
| TM-03 | 0.75 | 0.38 | yes | yes | 0.00 | yes |
| TM-04 | 0.67 | 0.33 | yes | yes | 0.00 | yes |
| TM-05 | 0.67 | 0.33 | yes | yes | 0.00 | yes |
| TM-06 | 1.00 | 0.75 | yes | yes | 0.00 | yes |

The mark for the planted claim uses only the SCORE (it must fall). The column 'names the planted claim' is for information: a judge that names the claim but whose score does not fall shows a score that is too coarse (a short answer has few claims), not a judge that cannot see.

| Pass mark (written first) | Result | |
|---|---|---|
| enough answers judged | 21 of 21 (mark: at least 18) | PASS |
| faithfulness, on average | 0.69 (mark: at least 0.85) | FAIL |
| answers that are faithful | 62% at 0.7 or higher (mark: at least 85%) | FAIL |
| relevancy, on average | 0.85 (mark: at least 0.8) | PASS |
| answers that are relevant | 86% at 0.7 or higher (mark: at least 85%) | PASS |
| the judge catches a planted false claim | 100% of 6 controls (mark: at least 80%) | PASS |
| the judge catches an off-topic answer | 100% of 6 controls (mark: at least 80%) | PASS |
| few judge errors | 0% of 54 judge calls (mark: at most 10%) | PASS |

**6 of 8 marks passed.**

Faithfulness is counted strictly: a claim that the tool results do not mention counts against the answer, not only a claim they contradict. Limits: one judge model and one run (an AI judge is not repeatable); 21 questions written by the author of the app; the judge reads the same tool results the assistant read, so it can tell whether the answer follows from them, not whether a tool is wrong.
