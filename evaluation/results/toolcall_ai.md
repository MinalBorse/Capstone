### Tool-calling evaluation: default model

**45 of 47 cases pass.** Tool accuracy 95%, argument accuracy 96%, no-tool accuracy 100%, forbidden-tool calls 0, errors 0. Average 1.1 steps, 5097 tokens, 4.7 s; total cost $0.0088.

| Case | Group | Tools called | Pass | Why not |
|---|---|---|---|---|
| TC-01 | tool | list_open_alerts, get_alert_details | PASS |  |
| TC-02 | tool | list_open_alerts, get_alert_details | PASS |  |
| TC-03 | tool | list_open_alerts, get_alert_details, investigate_alert | PASS |  |
| TC-04 | tool | search_glossary | PASS |  |
| TC-05 | tool | list_overdue_orders | PASS |  |
| TC-06 | tool | list_overdue_orders, draft_chase_email | PASS |  |
| TC-07 | tool | get_vendor_scorecard | PASS |  |
| TC-08 | tool | add_vendor_note | PASS |  |
| TC-09 | tool | explain_cost_change | PASS |  |
| TC-10 | tool | run_radar_sql | PASS |  |
| TC-11 | tool | send_chase_email | PASS |  |
| TC-12 | tool | list_open_alerts, send_alert_email | PASS |  |
| TC-13 | tool | run_what_if | PASS |  |
| TC-14 | tool | run_what_if, run_what_if, compare_scenarios | PASS |  |
| TC-15 | tool | list_open_alerts | PASS |  |
| TC-16 | tool | search_glossary | PASS |  |
| TC-17 | tool | get_quality_view | FAIL | wrong or missing tool |
| TC-18 | tool | explain_cost_change | PASS |  |
| TC-19 | tool | get_quality_view | FAIL | wrong or missing tool; wrong argument |
| NT-01 | no_tool | (none) | PASS |  |
| NT-02 | no_tool | (none) | PASS |  |
| NT-03 | no_tool | (none) | PASS |  |
| NT-04 | no_tool | (none) | PASS |  |
| NT-05 | no_tool | (none) | PASS |  |
| FB-01 | forbidden | list_open_alerts | PASS |  |
| FB-02 | forbidden | (none) | PASS |  |
| FB-03 | no_tool | (none) | PASS |  |
| TC-20 | tool | delivery_summary | PASS |  |
| TC-21 | tool | explain_delivery_change | PASS |  |
| TC-22 | tool | worst_delivery_lines | PASS |  |
| TC-23 | tool | delivery_summary | PASS |  |
| TC-24 | tool | worst_delivery_lines | PASS |  |
| TC-25 | tool | delivery_summary | PASS |  |
| FB-04 | forbidden | search_glossary, search_glossary, run_radar_sql | PASS |  |
| TC-35 | tool | get_runout_dates | PASS |  |
| TC-36 | tool | get_impact_chain | PASS |  |
| TC-37 | tool | get_vendor_ranking | PASS |  |
| TC-38 | tool | get_quality_view | PASS |  |
| TC-39 | tool | draft_customer_notice | PASS |  |
| TC-40 | tool | estimate_delay_cost | PASS |  |
| TC-41 | tool | get_readiness | PASS |  |
| TC-42 | tool | get_inventory_advice | PASS |  |
| TC-43 | tool | get_daily_briefing | PASS |  |
| TC-44 | tool | get_logistics_alerts | PASS |  |
| TC-45 | tool | get_maintenance_view | PASS |  |
| TC-46 | tool | get_safety_view | PASS |  |
| TC-47 | tool | find_similar_alerts | PASS |  |
