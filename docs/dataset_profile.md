# Dataset profile: the e-bike component maker (SAP-shaped, synthetic)

Generated from the real database by a script, so it always matches the data. **All data is made up.**
Table and field ideas are SAP-style; no real SAP data or content is used.

| Table | Rows | What it is | Columns |
|---|---|---|---|
| `bom` | 35 | bill of materials, 2 levels of links (3 levels of material) | `parent_material_id`, `child_material_id`, `qty_per_parent`, `level` |
| `consumption` | 9,268 | raw material used by each production order, with batch and cost | `order_id`, `material_id`, `batch_id`, `qty`, `unit_cost`, `posting_date` |
| `customers` | 20 | customers (with fake personal contact columns, for the privacy tests) | `customer_id`, `customer_name`, `country`, `contact_name`, `contact_email` |
| `deliveries` | 7,608 | shipments to customers | `delivery_id`, `sales_order_id`, `ship_date`, `qty_shipped`, `freight_cost`, `carrier`, `delivery_date` |
| `info_records` | 18 | vendor price and lead time per raw material | `vendor_id`, `material_id`, `base_price`, `base_lead_days` |
| `inspection_lots` | 261 | quality inspection of delivered batches | `lot_id`, `batch_id`, `material_id`, `vendor_id`, `inspection_date`, `sample_size`, `defects_found` |
| `machine_downtime` | 101 | **invented demonstration data:** planned maintenance and breakdowns of the six lines (not connected to production) | `downtime_id`, `plant_id`, `line_id`, `downtime_date`, `hours`, `kind`, `scheduled_date` |
| `material_changes` | 3 | change log of master data | `change_date`, `material_id`, `plant_id`, `field`, `old_value`, `new_value` |
| `material_plant` | 22 | planned lead time, safety stock and lot size per plant | `material_id`, `plant_id`, `planned_lead_time_days`, `safety_stock_qty`, `lot_size_qty` |
| `materials` | 32 | raw materials, sub-assemblies, finished products | `material_id`, `material_name`, `material_type`, `unit`, `created_date` |
| `near_misses` | 153 | **invented demonstration data:** near-misses by plant and area, with no personal data | `near_miss_id`, `plant_id`, `area`, `event_date`, `category`, `severity`, `closed_date` |
| `plants` | 3 | factories | `plant_id`, `plant_name` |
| `production_costs` | 1,920 | labour and machine cost per order | `order_id`, `material_cost`, `labour_cost`, `machine_cost` |
| `production_orders` | 1,920 | production orders: planned and real dates, good and scrap units | `order_id`, `material_id`, `plant_id`, `line_id`, `planned_start`, `planned_finish`, `actual_start`, `actual_finish`, `qty_started`, `qty_good`, `qty_scrap`, `key_batch_id` |
| `purchase_orders` | 1,015 | purchase orders with promised and real dates and price | `po_id`, `po_item`, `vendor_id`, `plant_id`, `material_id`, `order_date`, `qty_ordered`, `unit_price`, `promised_date`, `goods_receipt_date`, `gr_posting_date`, `qty_received`, `batch_id` |
| `safety_inspections` | 136 | **invented demonstration data:** scheduled safety inspections by plant and area | `inspection_id`, `plant_id`, `area`, `scheduled_date`, `due_date`, `done_date` |
| `sales_orders` | 7,680 | customer orders | `sales_order_id`, `customer_id`, `material_id`, `qty`, `order_date`, `requested_date` |
| `stock_snapshot` | 10,054 | daily raw material stock per plant | `snapshot_date`, `plant_id`, `material_id`, `stock_qty` |
| `vendors` | 10 | suppliers | `vendor_id`, `vendor_name`, `country` |

*Updated 2026-11-25 from the development dataset (seed 42). `deliveries` gained `carrier` and `delivery_date` (logistics, no other value changed). The last three tables (`machine_downtime`, `near_misses`, `safety_inspections`) are **invented demonstration data** added in batch E: they hold a plant, an area or a line, a fixed category and dates, and **no personal data**. The held-out and validation datasets have the same tables and the same row counts for these three. The answer keys list the optional incidents I6 to I12 only for the extra test factories.*
