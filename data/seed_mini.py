"""Create a small InsightHub practice database (data/insighthub.duckdb).

It mimics a bike company with customers, products, orders and order lines
over the last 6 months. One problem is planted on purpose:
in the most recent full month, the Southwest territory gave much higher
discounts than usual, which lowers gross margin.

Later in the course you replace this with AdventureWorks. The agent code
stays the same; only the database changes.

Run:  uv run python data/seed_mini.py

THE CONCEPTS USED HERE
    A test you can trust  -> the PLANTED problem is a known right answer, so we
                             can check that the agent really finds it (the
                             evaluation's "Why did gross margin drop?" question)
    Repeatable data       -> random.seed(42): the same "random" orders each time,
                             for the same date
    Separation            -> the agent never depends on this script: replace the
                             database, and the agent code stays the same

RE-RUN IT BEFORE A DEMO (finding R3-6, 2026-11-04)
    The data ends on the day it was created, and the planted problem sits in the
    last full month AT THAT TIME. Weeks later, "last month" is incomplete and the
    problem has moved to an earlier month. Re-running this script fixes both.
    It only replaces the company data: users, chats and preferences are safe.
"""

import csv
import random
import tempfile
from datetime import date, timedelta
from pathlib import Path

import duckdb

random.seed(42)
DB_PATH = Path(__file__).parent / "insighthub.duckdb"

TERRITORIES = ["Northwest", "Southwest", "Central", "Northeast", "Germany", "France"]
PRODUCTS = [
    # (id, name, category, list_price, unit_cost)
    (1, "Mountain-200", "Mountain bikes", 2300.0, 1250.0),
    (2, "Road-550", "Road bikes", 1700.0, 950.0),
    (3, "Touring-1000", "Touring bikes", 2400.0, 1400.0),
    (4, "Sport helmet", "Accessories", 35.0, 13.0),
    (5, "Water bottle", "Accessories", 5.0, 1.9),
    (6, "Long-sleeve jersey", "Clothing", 50.0, 22.0),
]


def bulk_insert(con: duckdb.DuckDBPyConnection, table: str, rows: list[tuple]) -> None:
    """Write rows to a temporary CSV file and load it with one COPY statement."""
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / f"{table}.csv"
        with open(path, "w", newline="", encoding="utf-8") as f:
            csv.writer(f).writerows(rows)
        con.execute(f"COPY {table} FROM '{path.as_posix()}' (HEADER false)")


def last_full_month(today: date) -> tuple[date, date]:
    first_this_month = today.replace(day=1)
    last_day_prev = first_this_month - timedelta(days=1)
    return last_day_prev.replace(day=1), last_day_prev


def main() -> None:
    if DB_PATH.exists():
        DB_PATH.unlink()
    con = duckdb.connect(str(DB_PATH))

    con.execute("""
        CREATE TABLE customers (
            customer_id INTEGER PRIMARY KEY,
            customer_name VARCHAR,
            territory VARCHAR
        )""")
    con.execute("""
        CREATE TABLE products (
            product_id INTEGER PRIMARY KEY,
            product_name VARCHAR,
            category VARCHAR,
            list_price DOUBLE,
            unit_cost DOUBLE
        )""")
    con.execute("""
        CREATE TABLE orders (
            order_id INTEGER PRIMARY KEY,
            customer_id INTEGER,
            order_date DATE
        )""")
    con.execute("""
        CREATE TABLE order_items (
            order_id INTEGER,
            product_id INTEGER,
            quantity INTEGER,
            unit_price DOUBLE,
            discount_pct DOUBLE
        )""")

    customers = []
    cid = 1
    for territory in TERRITORIES:
        for i in range(1, 9):
            customers.append((cid, f"{territory} Cycles {i:02d}", territory))
            cid += 1
    con.executemany("INSERT INTO customers VALUES (?, ?, ?)", customers)
    con.executemany("INSERT INTO products VALUES (?, ?, ?, ?, ?)", PRODUCTS)

    today = date.today()
    start = (today.replace(day=1) - timedelta(days=180)).replace(day=1)
    planted_start, planted_end = last_full_month(today)

    orders, items = [], []
    oid = 1
    day = start
    while day < today:
        for _ in range(random.randint(4, 9)):
            customer = random.choice(customers)
            orders.append((oid, customer[0], day))
            for product in random.sample(PRODUCTS, k=random.randint(1, 3)):
                discount = random.choice([0.0, 0.0, 0.02, 0.05])
                # Planted problem: heavy discounts in Southwest last month.
                # (The answer the agent must find; see evaluation/golden_set.py.)
                if customer[2] == "Southwest" and planted_start <= day <= planted_end:
                    discount = random.choice([0.10, 0.12, 0.15])
                items.append((oid, product[0], random.randint(1, 4), product[3], discount))
            oid += 1
        day += timedelta(days=1)

    # Bulk load through temporary CSV files: much faster than row-by-row inserts
    bulk_insert(con, "orders", orders)
    bulk_insert(con, "order_items", items)
    con.close()
    print(f"Created {DB_PATH} with {len(orders)} orders and {len(items)} order lines.")
    print(f"Planted problem: Southwest discounts {planted_start} to {planted_end}.")


if __name__ == "__main__":
    main()
