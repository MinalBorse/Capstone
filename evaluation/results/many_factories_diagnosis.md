### Which causes the graph confuses (re-run of 6 weak factories: 1007 (45% of 29), 1010 (42% of 38), 1022 (42% of 19), 1025 (48% of 25), 1004 (52% of 25), 1013 (52% of 29))

| Incident that really happened | True cause label | Alerts | Right | The graph's wrong answers |
|---|---|---|---|---|
| DEMAND_SURGE | demand_surge | 5 | 1 (20%) | master_data_error x4 |
| SUPPLIER_LEADTIME_DRIFT | vendor_slowdown | 113 | 29 (26%) | master_data_error x77, demand_surge x7 |
| SCRAP_SPIKE | bad_batch | 6 | 6 (100%) | none |
| MASTER_DATA_LEADTIME | master_data_error | 29 | 29 (100%) | none |
| PRICE_JUMP | price_increase | 12 | 12 (100%) | none |