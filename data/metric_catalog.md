# InsightHub metric catalog

The official business definitions for InsightHub. Each "##" section is one
entry. The AI searches these entries with the search_catalog tool.
Edit this file to add or change definitions; no code changes are needed.
The AI reads this text, so treat changes like code changes: have someone
review them before they go live (security finding R2-3).

## Revenue
Net revenue after discounts. Formula: SUM(quantity * unit_price * (1 - discount_pct)) from order_items.
Also called net sales. Amounts have no currency in this database.
Do not confuse with gross sales, which is before discounts.

## Gross sales
Sales value before any discount. Formula: SUM(quantity * unit_price) from order_items.
Also called list-price sales. Use it as the base for the discount rate.

## Cost
Cost of the goods sold. Formula: SUM(quantity * unit_cost), with unit_cost from the products table.
Unit costs are fixed per product in this database.

## Gross margin
Share of revenue left after the cost of goods. Formula: (revenue - cost) / revenue * 100, in percent.
Also called gross margin percent or profit margin. A change in gross margin is measured in percentage points (pts).
Normal company gross margin is about 42 to 43 percent.

## Gross profit
Revenue minus cost, as an amount. Formula: SUM(revenue) - SUM(cost).
Gross profit can rise while gross margin falls, when sales volume grows.

## Discount rate
Average discount given, weighted by sales value. Formula: SUM(quantity * unit_price * discount_pct) / SUM(quantity * unit_price) * 100.
Normal discount rate is about 2 percent.

## Discount policy
Standard discounts are 0, 2 or 5 percent. Any discount above 10 percent needs approval from the sales director.
A territory or customer with many discounts above 10 percent breaks the pricing policy and lowers gross margin.

## Average order value
Average revenue per order. Formula: revenue / COUNT(DISTINCT order_id).
Also called AOV or basket size.

## Order count
Number of orders. Formula: COUNT(DISTINCT order_id) from the orders table.
One order can contain several products (several rows in order_items).

## Units sold
Number of items sold. Formula: SUM(quantity) from order_items.

## Active customer
A customer with at least one order in the last 90 days.
Formula: COUNT(DISTINCT customer_id) from orders WHERE order_date >= today minus 90 days.

## Revenue per customer
Revenue divided by the number of customers who ordered in the same period.
Formula: revenue / COUNT(DISTINCT customer_id).

## Last month and current month
"Last month" means the last full calendar month. The current month is still in progress,
so its totals are incomplete and must not be compared with full months.

## Territory
The sales region of a customer, stored in customers.territory.
Territories: Northwest, Southwest, Central, Northeast, Germany, France. Each territory has 8 customers.

## Product category
The product group, stored in products.category: Mountain bikes, Road bikes, Touring bikes, Accessories, Clothing.
Bikes bring most of the revenue; accessories and clothing have higher margins but small revenue.

## Table orders
One row per order: order_id, customer_id, order_date. Join to order_items with order_id and to customers with customer_id.

## Table order_items
One row per product in an order: order_id, product_id, quantity, unit_price, discount_pct.
discount_pct is a fraction: 0.05 means 5 percent.

## Table customers
One row per customer: customer_id, customer_name, territory.

## Table products
One row per product: product_id, product_name, category, list_price, unit_cost.
