# E-bike factory glossary

The official definitions for the Risk Radar. Each "##" section is one entry.
The second line of every entry says which departments may read it:
"Departments: All" or a list such as "Departments: Purchasing, Logistics".
The AI searches these entries with the search_glossary tool, and only sees the
entries of the user's own department (plus "All").

Everything here is made up for a practice company. Entries marked [sample policy]
are invented examples, not real company rules.

## Lead time
Departments: Purchasing, Logistics
Days between placing a purchase order (order_date) and the goods receipt (goods_receipt_date) in the purchase_orders table.
Also called delivery time or real lead time. Compare it with the planned lead time, which is the promise.

## Planned lead time
Departments: Purchasing, Logistics
The delivery time stored in master data, per material and plant (material_plant.planned_lead_time_days). It is used to calculate the promised date of a purchase order and the re-order point.
If it is far too short, the plant orders too late and stock runs out.

## Master data change
Departments: Purchasing
A row in the material_changes table: who changed which field of a material, and the old and new value. A wrong planned lead time typed into master data is caught by the MASTER_DATA_LEADTIME_GAP rule on the day it is made.

## Purchase price variance
Departments: Purchasing, Production
The difference between the price paid and the usual price of a material. The PRICE_JUMP rule compares the last two purchase prices with the median of earlier ones.
[sample policy] A price rise above 8 percent must be discussed with the vendor within 10 days.

## Vendor on-time delivery
Departments: Purchasing
Share of goods receipts that arrive on or before the promised date. A vendor whose real lead time keeps rising is a supplier risk.

## Scrap rate
Departments: Production
Scrapped units divided by started units, from the production_orders table (qty_scrap / qty_started). Normal for every product here is about 2 percent.
The SCRAP_SPIKE rule compares the last 7 days with the 90 days before.

## Yield
Departments: Production
Good units divided by started units. Yield is 1 minus the scrap rate.

## Key batch
Departments: Production, Purchasing
Each finished product has one key raw material whose batch is tracked. production_orders.key_batch_id says which batch of that material the order used first. Inspection results for the batch are in the inspection_lots table.

## Inspection lot
Departments: Production, Purchasing
A quality inspection of a delivered batch: sample_size items checked, defects_found found. Normal defect rate is about 1 percent. A batch with about 9 percent defects is a bad batch.

## Cost per good unit
Departments: Production
Total cost (material plus labour plus machine) divided by good units made. Material cost comes from the consumption table, labour and machine cost from production_costs.

## Cost bridge
Departments: Production, Purchasing
A split of the change in cost per good unit between two months into price effects (per material), scrap effects, and labour and machine efficiency. The pieces add up to the total change.
Because material is used oldest batch first, a price rise reaches the cost of finished units only after older, cheaper batches are used up.

## Safety stock
Departments: Logistics, Purchasing
Stock kept for surprises, per material and plant (material_plant.safety_stock_qty). Here it equals about 5 days of normal use.

## Stock cover breach
Departments: Logistics
The STOCK_COVER_BREACH rule: stock below half of the safety stock on 4 days in a row, from the stock_snapshot table. It is a symptom. The cause can be a slow vendor, a demand surge, or a wrong planned lead time.

## Days of cover
Departments: Logistics
Stock divided by average daily use. How many days the stock lasts at the current speed.

## Demand surge
Departments: Logistics, Production
A period when a product is made and sold much faster than usual, so its raw materials are used faster than the re-order point expects.

## On-time delivery
Departments: Logistics
Share of deliveries shipped on or before the requested date (deliveries.ship_date compared with sales_orders.requested_date).

## Alert severity
Departments: All
An alert is "warn" (look at it this week) or "urgent" (look at it today). Every alert shows the numbers behind it.

## Alert emails
Departments: All
An alert email is sent only after a person approves it. The recipient is always the data steward of the owning department. The AI writes the subject and body, and never chooses the recipient.

## Answer rules
Departments: All
Answers use only numbers that appear in tool results. If the data does not show something, say so. Short sentences. Name the entity (vendor, material, plant, product) in every answer.

## OTIF for purchase orders
Departments: Purchasing, Logistics
On time in full: a purchase order line counts as OTIF when it was received inside the delivery window AND within the quantity tolerance. Default window: from 3 days before to 1 day after the promised date. Default quantity: 98 to 110 percent of the ordered quantity. A line that is on time but short is not OTIF.
The window changes the number a lot, so always say which window was used. [sample policy] Target: 95 percent.

## Schedule compliance (CTS)
Departments: Purchasing, Logistics
Compliance to schedule: the share of lines that arrived on time, inside the delivery window around the promised date. It ignores quantity. A line that arrives too early also misses the window, because early goods need storage.

## Volume compliance (VC)
Departments: Purchasing, Logistics
The share of lines delivered in full: the received quantity is within the quantity tolerance of the ordered quantity (default 98 to 110 percent). It ignores timing.

## OTIF for customers
Departments: Logistics
The share of customer orders shipped on time and in full. On time means shipped no later than 1 day after the requested date. Shipping early is never a miss. The data only has the ship date, not the delivery date at the customer, so this is OTIF at shipment. An order that is due but not shipped counts as a miss.

## OTIF bridge
Departments: Purchasing, Logistics
An exact split of the change in OTIF between two periods into points per vendor or customer. For each one: its own performance (it got better or worse) and its share of the lines (it delivered more or fewer lines than before). All parts add up to the total change.
Few lines make a percentage shaky: under 10 lines in a period, treat the figure as a hint, not a fact.

