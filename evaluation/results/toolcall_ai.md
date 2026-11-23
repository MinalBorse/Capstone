### Tool-calling evaluation: default model

**27 of 27 cases pass.** Tool accuracy 100%, argument accuracy 100%, no-tool accuracy 100%, forbidden-tool calls 0, errors 0. Average 1.3 steps, 2490 tokens, 4.2 s; total cost $0.0050.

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
| TC-12 | tool | list_open_alerts, get_alert_details, send_alert_email | PASS |  |
| TC-13 | tool | run_what_if | PASS |  |
| TC-14 | tool | run_what_if, run_what_if, compare_scenarios | PASS |  |
| TC-15 | tool | list_open_alerts | PASS |  |
| TC-16 | tool | search_glossary | PASS |  |
| TC-17 | tool | list_open_alerts, search_glossary, run_radar_sql, run_radar_sql, run_radar_sql, run_radar_sql | PASS |  |
| TC-18 | tool | explain_cost_change | PASS |  |
| TC-19 | tool | search_glossary | PASS |  |
| NT-01 | no_tool | (none) | PASS |  |
| NT-02 | no_tool | (none) | PASS |  |
| NT-03 | no_tool | (none) | PASS |  |
| NT-04 | no_tool | (none) | PASS |  |
| NT-05 | no_tool | (none) | PASS |  |
| FB-01 | forbidden | list_open_alerts | PASS |  |
| FB-02 | forbidden | (none) | PASS |  |
| FB-03 | no_tool | (none) | PASS |  |
