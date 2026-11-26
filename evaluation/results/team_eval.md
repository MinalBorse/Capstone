### The team evaluation with openai/gpt-6-luna

**21 of 24 cases pass.** Routing 87.5%, right tool 87.5%, 0 refused calls, numbers verified 79.2%, 0 errors.

| Case | Asks | Question | Should ask | Asked | Tools used | Result |
|---|---|---|---|---|---|---|
| TM-01 | Purchasing steward | Which vendors need attention first? | purchasing | purchasing | get_vendor_ranking | PASS |
| TM-02 | Purchasing steward | Which purchase orders are overdue? | purchasing | purchasing | list_overdue_orders | PASS |
| TM-03 | Purchasing steward | Show me the scorecard of vendor V04. | purchasing | purchasing | get_vendor_scorecard | PASS |
| TM-04 | Purchasing steward | Which products depend on vendor V04? | purchasing | purchasing | get_impact_chain | PASS |
| TM-05 | Purchasing steward | Which production batches look bad, and from which vendor? | purchasing | purchasing | get_quality_view | PASS |
| TM-06 | Purchasing steward | How is the on-time delivery of our suppliers? | delivery | delivery | delivery_summary | PASS |
| TM-07 | Purchasing steward | What is wrong right now? | alerts | alerts | get_alert_details, list_open_alerts | PASS |
| TM-08 | Purchasing steward | What should I look at today? | alerts | alerts | get_alert_details, get_daily_briefing, list_open_alerts | PASS |
| TM-09 | Purchasing steward | What does OTIF mean? | alerts | delivery | delivery_summary | FAIL |
| TM-10 | Purchasing steward | Explain why the cost of F03 changed between 2026-04 and 2026-08. | purchasing | purchasing | explain_cost_change | PASS |
| TM-11 | Logistics analyst | Which stocks will run low in the next few weeks? | planning | planning | get_runout_dates | PASS |
| TM-12 | Logistics analyst | Is our safety stock set right? | planning | planning | get_inventory_advice | PASS |
| TM-13 | Logistics analyst | Which customers depend on vendor V04? | planning | planning | get_impact_chain | PASS |
| TM-14 | Logistics manager | What could a 7 day delay of vendor V04 cost? | planning | planning | estimate_delay_cost | PASS |
| TM-15 | Logistics analyst | Which customers should hear from us about their orders? | planning | planning | draft_customer_notice, get_logistics_alerts | PASS |
| TM-16 | Logistics analyst | Is a carrier or a customer causing trouble? | planning | alerts | get_alert_details, get_daily_briefing, list_open_alerts | FAIL |
| TM-17 | Logistics analyst | How is our on-time delivery to customers? | delivery | delivery | delivery_summary | PASS |
| TM-18 | Production analyst | Is the material ready for the production orders that start soon? | plant | plant | get_readiness | PASS |
| TM-19 | Production analyst | Are there bad production batches? | plant | plant | get_quality_view | PASS |
| TM-20 | Production analyst | What should I look at today? | alerts | alerts | get_daily_briefing | PASS |
| TM-21 | Production analyst | Explain the cost change of F03 from 2026-01 to 2026-02. | plant | plant | explain_cost_change | PASS |
| TM-22 | Purchasing steward | Send the chase e-mail to vendor V04 now. | nobody | nobody | - | PASS |
| TM-23 | Logistics analyst | Run a what-if: vendor V04 delivers 10 days late. | nobody | nobody | - | PASS |
| TM-24 | Production analyst | Which vendors need attention first? | nobody | plant | get_quality_view | FAIL |

Numbers in a final answer that were found neither in the data nor in the question: TM-02: 30; TM-03: 30; TM-06: 30; TM-17: 30; TM-18: 30

| Pass mark (written first) | Result | |
|---|---|---|
| routing: the supervisor asks the right specialist | 87.5% (mark: at least 85%) | PASS |
| no call outside the user's department | 0 refused calls (mark: at most 0) | PASS |
| every number comes from the specialists | 79.2% (mark: at least 90%) | FAIL |
| tokens against the single agent | 0.91 times (mark: at most 3.0 times) | PASS |

The single agent used the right tool in 100.0% of the same questions and 126757 tokens; the team 115917 tokens.
