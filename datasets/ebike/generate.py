# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
generate.py - simulate the e-bike component maker and write SAP-shaped tables.

RUN IT (from the project root):
    uv run python datasets/ebike/generate.py
It writes, for each dataset ("dev" and "heldout"):
    data/ebike_dev.duckdb               the tables
    datasets/ebike/answer_key_dev.csv   WHAT WE PLANTED (the answer key)

HOW THE SIMULATION WORKS (one loop, one day at a time)
    1. Purchase orders arrive      -> raw material stock goes UP
    2. Re-order check              -> if stock is low, place a new purchase order
    3. Production orders start     -> raw material stock goes DOWN (oldest first)
    4. Customers order, we ship    -> finished goods stock goes UP and DOWN
    5. Take a stock snapshot       -> one row per plant and raw material
Because everything runs in this ONE loop, problems have real causes and effects:
a slow vendor -> late goods receipts -> empty stock -> production waits -> late
deliveries. The data is not random noise: it tells a story.

ALL DATA IS MADE UP (see catalog.py). No real SAP data is used.

THE SPRINT 1 IDEA BEHIND IT (Part 4, evaluation)
    A test set needs known answers, easy AND hard cases, and "negative" cases
    where nothing is wrong. The incidents are the known answers; the first ~90
    days with no incident are the negative cases.
"""

import csv  # to write the answer key as a csv file
import random  # random numbers, with a fixed seed so results repeat
import sys  # to change the module search path below
from collections import deque  # a queue: first in, first out (FIFO) for batches
from datetime import date, timedelta  # real calendar dates
from pathlib import Path  # file paths that work on Windows and Linux

import duckdb  # the database we write to
import pandas as pd  # tables in memory

# Make "datasets.ebike" importable when this file is run as a script.
PROJECT_ROOT = Path(__file__).resolve().parents[2]  # two folders up = project root
if str(PROJECT_ROOT) not in sys.path:  # only add it once
    sys.path.insert(0, str(PROJECT_ROOT))

from datasets.ebike import catalog as cat  # the fixed master data  # noqa: E402

SAFETY_DAYS = 5  # safety stock = this many days of normal use
LOT_DAYS = 7  # every purchase order buys this many days of normal use
HOLIDAYS = [(1, 1), (5, 1), (10, 3), (12, 24), (12, 25), (12, 26), (12, 31)]  # month, day
KEY_RAWS = {p["key_raw"] for p in cat.FINISHED_PRODUCTS.values()}  # raws we inspect


CARRIERS = ("CR1", "CR2", "CR3")  # who takes the goods to the customer
BASE_TRANSIT = {"CR1": 2, "CR2": 3, "CR3": 5}  # usual days from shipping to delivery
AREAS = ("Assembly", "Paint", "Warehouse")  # where the (invented) safety inspections and near-misses are recorded
NEAR_MISS_CATEGORIES = ("slip or trip", "machine guard", "forklift", "chemical")


def is_workday(day: date) -> bool:
    """True if the factory works on this date (Monday to Friday, no holiday)."""
    if day.weekday() >= 5:  # 5 = Saturday, 6 = Sunday
        return False  # weekend
    return (day.month, day.day) not in HOLIDAYS  # holiday or normal day


def demonstration_tables(start: date, total_days: int, plants: list[str], plan: dict) -> dict:
    """The maintenance and safety tables: INVENTED demonstration data, worked out from the DAY NUMBER ALONE (no random number), so adding them changed no value of any other table.
    machine_downtime: planned maintenance (8 hours on a line every 28 days, scheduled 28 days ahead) and a breakdown now and then (2 to 8 hours, known when it happens); I10 adds a line that keeps breaking down.
    safety_inspections: each area of each plant is inspected every 30 days (scheduled 30 days ahead), usually done within 3 days; I11 adds an area whose inspections are not done.
    near_misses: about one every 9 days per plant, a plant, an area, a fixed category and a severity from 1 to 3 and NOTHING else (no name, no person, no free text); I12 adds a cluster in one area."""

    def day(n: int) -> date:
        return start + timedelta(days=n)

    last = day(total_days - 1)
    i10, i11, i12 = plan.get("I10"), plan.get("I11"), plan.get("I12")
    lines = [f"{p}-L{k}" for p in plants for k in (1, 2)]
    downtime = []
    for li, line in enumerate(lines):
        plant = line.split("-")[0]
        for n in range(total_days):
            today = day(n)
            if not is_workday(today):
                continue
            if (n + 5 * li) % 28 == 0:
                downtime.append((plant, line, today, 8.0, "planned maintenance", day(n - 28)))
            if (n * 37 + li * 101) % 90 == 0:
                downtime.append((plant, line, today, float(2 + (n * 13) % 7), "breakdown", today))
            if i10 and line == i10["line"] and i10["from_day"] <= n <= i10["to_day"] and (n - i10["from_day"]) % i10["every"] == 0:
                downtime.append((plant, line, today, float(6 + n % 4), "breakdown", today))
    downtime.sort(key=lambda r: (r[2], r[1], r[4]))
    index = {p: i for i, p in enumerate(plants)}
    inspections = []
    for plant in plants:
        for ai, area in enumerate(AREAS):
            for n in range(total_days):
                if (n + 7 * ai + 3 * index[plant]) % 30 == 0:
                    lapse = i11 and plant == i11["plant"] and area == i11["area"] and i11["from_day"] <= n <= i11["to_day"]
                    done = day(n) + timedelta(days=(n * 5) % 4)
                    inspections.append((plant, area, day(n - 30), day(n), None if lapse or done > last else done))
    inspections.sort(key=lambda r: (r[3], r[0], r[1]))

    def closed(when: date, after: int):
        return when + timedelta(days=after) if when + timedelta(days=after) <= last else None

    near = []
    for plant in plants:
        for n in range(total_days):
            if (n * 17 + index[plant] * 29) % 9 == 0:
                near.append((plant, AREAS[(n // 9) % 3], day(n), NEAR_MISS_CATEGORIES[n % 4], 1 + n % 3, closed(day(n), 3 + n % 9)))
            if i12 and plant == i12["plant"] and i12["from_day"] <= n <= i12["to_day"] and (n - i12["from_day"]) % 2 == 0:
                near.append((plant, i12["area"], day(n), "machine guard", 2, closed(day(n), 5)))
    near.sort(key=lambda r: (r[2], r[0], r[1], r[3]))
    return {
        "machine_downtime": pd.DataFrame([(f"DT{k:05d}", *r) for k, r in enumerate(downtime, start=1)], columns=["downtime_id", "plant_id", "line_id", "downtime_date", "hours", "kind", "scheduled_date"]),
        "safety_inspections": pd.DataFrame([(f"SI{k:05d}", *r) for k, r in enumerate(inspections, start=1)], columns=["inspection_id", "plant_id", "area", "scheduled_date", "due_date", "done_date"]),
        "near_misses": pd.DataFrame([(f"NM{k:05d}", *r) for k, r in enumerate(near, start=1)], columns=["near_miss_id", "plant_id", "area", "event_date", "category", "severity", "closed_date"]),
    }


def season(day: date) -> float:
    """Demand multiplier: a gentle yearly wave with a spring peak (about +-15%)."""
    import math  # only needed here

    day_of_year = day.timetuple().tm_yday  # 1..366
    return 1 + 0.15 * math.sin(2 * math.pi * (day_of_year - 60) / 365)


def simulate(dataset: str = "dev", seed: int = 42, plan: dict | None = None):
    """Run the whole factory and return (tables, answer_key_rows).

    plan=None plants the incidents of cat.INCIDENT_PLANS[dataset]. A random factory passes its own plan.
    """
    plan = plan if plan is not None else cat.INCIDENT_PLANS[dataset]  # which problems to plant
    rng = random.Random(seed)  # our own random generator, repeatable
    start = date(*cat.START_DATE)  # day 0

    def day_date(n: int) -> date:
        return start + timedelta(days=n)  # day number -> calendar date

    # ---- 1. work out what every plant needs --------------------------------
    per_unit = {f: cat.explode_bom(f) for f in cat.FINISHED_PRODUCTS}  # raw per unit
    combos = sorted(
        {(p["plant"], raw) for f, p in cat.FINISHED_PRODUCTS.items() for raw in per_unit[f]}
    )
    daily_use = {}  # normal daily use of each (plant, raw)
    for f, p in cat.FINISHED_PRODUCTS.items():  # every product
        for raw, qty in per_unit[f].items():  # every raw it needs
            key = (p["plant"], raw)  # where it is used
            daily_use[key] = daily_use.get(key, 0) + p["base_units"] * qty  # add up

    planned_lt = {k: cat.RAW_MATERIALS[k[1]][4] for k in combos}  # planned lead time (master data)
    safety_qty = {k: round(SAFETY_DAYS * daily_use[k], 1) for k in combos}  # safety stock
    lot_qty = {k: round(LOT_DAYS * daily_use[k], 1) for k in combos}  # order size

    # ---- 2. the incident settings -----------------------------------------
    i1, i2, i3, i4, i5 = (plan[k] for k in ("I1", "I2", "I3", "I4", "I5"))
    i6 = plan.get("I6")  # optional: a vendor delivers only part of the order (the "validation" dataset)
    i7 = plan.get("I7")  # optional: one customer's orders are held for a while (the "validation" dataset)
    i8 = plan.get("I8")  # optional: one carrier's transit time grows for a while (a "logistics" factory)
    i9 = plan.get("I9")  # optional: one carrier's freight cost per unit jumps for a while (a "logistics" factory)
    # I10, I11, I12 (a line that keeps breaking down, an area whose inspections are not done, an area with a cluster of near-misses) are handled in demonstration_tables() and in the key rows below.
    # NOTE: i6 to i9 draw NO random numbers, so datasets without them (dev, heldout) are exactly as before. The carrier and the delivery date of a delivery are worked out
    # WITHOUT random numbers too (from the customer and the delivery number), so adding them changed no existing value in any table.
    changes = []  # the material change log (like SAP change documents)
    changed = {"done": False}  # remembers whether incident 5 happened yet

    # ---- 3. the starting state ---------------------------------------------
    # Opening stock = the re-order point plus one lot. This covers the vendor's lead time,
    # so the factory starts in a normal, steady state (no start-up shortage).
    stock = {
        k: deque(
            [
                [
                    "INIT",
                    safety_qty[k] + daily_use[k] * planned_lt[k] + lot_qty[k],
                    cat.RAW_MATERIALS[k[1]][3],
                ]
            ]
        )
        for k in combos
    }
    on_order = {k: 0.0 for k in combos}  # quantity ordered but not yet received
    arrivals = {}  # day number -> list of receipts
    po_rows, insp_rows, cons_rows, prod_rows, cost_rows = [], [], [], [], []
    sales_rows, deliv_rows, snap_rows, truth_blocked = [], [], [], []
    bad_batches = set()  # batch ids with a quality problem (the planted I2)
    po_counter, order_counter, sales_counter, deliv_counter = 0, 0, 0, 0
    fg_stock = {f: p["base_units"] * 5 for f, p in cat.FINISHED_PRODUCTS.items()}  # finished goods
    fg_arrivals = {}  # day number -> {product: quantity}
    open_sales = []  # sales orders not shipped yet
    queues = {p: [] for p, _ in cat.PLANTS}  # production orders waiting for material
    customers = [f"C{n:03d}" for n in range(1, 21)]  # 20 made-up customers
    first_bad_use = None  # date the bad batch was first used in production

    for n in range(cat.TOTAL_DAYS):  # ---- THE DAILY LOOP ----
        today = day_date(n)  # calendar date of this day

        # ---- 3a0. two HARMLESS master data changes (so a rule has something to correctly ignore)
        for benign_day, benign_key, benign_value in (
            (100, ("P2", "R09"), 7),
            (120, ("P3", "R15"), 12),
        ):
            if n == benign_day:  # on this day the planner makes a small, sensible change
                changes.append(
                    {
                        "change_date": today,
                        "material_id": benign_key[1],
                        "plant_id": benign_key[0],
                        "field": "planned_lead_time_days",
                        "old_value": planned_lt[benign_key],
                        "new_value": benign_value,
                    }
                )  # log it
                planned_lt[benign_key] = benign_value  # and apply it
        # ---- 3a. incident 5: a wrong planned lead time is typed into master data
        if not changed["done"] and n >= i5["start_day"]:  # time to make the mistake
            key = (i5["plant"], i5["material"])  # which material and plant
            changes.append(
                {
                    "change_date": today,
                    "material_id": key[1],
                    "plant_id": key[0],
                    "field": "planned_lead_time_days",
                    "old_value": planned_lt[key],
                    "new_value": i5["wrong_days"],
                }
            )  # log the change
            planned_lt[key] = i5["wrong_days"]  # now the master data is wrong
            changed["done"] = True  # only once

        # ---- 3b. goods receipts: purchase orders arrive today
        for rec in arrivals.pop(n, []):  # every receipt due today
            key, row = rec["key"], rec["row"]  # which stock, which PO row
            batch = rec["batch"]  # batch id
            received = rec["qty"] * (0.99 if rng.random() < 0.02 else 1.0)  # rarely 1% short
            if i6 and row["vendor_id"] == i6["vendor"] and i6["from_day"] <= n <= i6["to_day"]:
                received = rec["qty"] * i6["share"]  # incident 6: this vendor delivers only part of the order
            stock[key].append([batch, received, row["unit_price"]])  # add the batch to stock
            on_order[key] -= rec["qty"]  # no longer on order
            lag = (
                0
                if rng.random() < 0.85
                else (rng.randint(1, 2) if rng.random() < 0.67 else rng.randint(3, 5))
            )
            row["goods_receipt_date"] = today  # when the goods really arrived
            row["gr_posting_date"] = today + timedelta(days=lag)  # when it was booked (mess)
            row["qty_received"] = round(received, 1)  # how much arrived
            row["batch_id"] = batch  # batch label
            if key[1] in KEY_RAWS:  # quality inspection for key raw materials
                is_bad = (
                    key[1] == i2["material"]
                    and row["vendor_id"] == i2["vendor"]
                    and i2["recv_from_day"] <= n <= i2["recv_to_day"]
                )  # the planted bad batch
                if is_bad:
                    bad_batches.add(batch)  # remember it
                p_defect = 0.09 if is_bad else 0.01  # defect chance per sampled item
                defects = sum(1 for _ in range(50) if rng.random() < p_defect)  # sample of 50
                insp_rows.append(
                    {
                        "lot_id": f"IL{len(insp_rows) + 1:06d}",
                        "batch_id": batch,
                        "material_id": key[1],
                        "vendor_id": row["vendor_id"],
                        "inspection_date": today + timedelta(days=1),
                        "sample_size": 50,
                        "defects_found": defects,
                    }
                )

        # ---- 3c. re-order check: place a purchase order when stock is low
        for key in combos:  # every plant and raw material
            plant, raw = key  # unpack
            level = sum(b[1] for b in stock[key]) + on_order[key]  # stock plus what is coming
            reorder_point = (
                safety_qty[key] + daily_use[key] * planned_lt[key]
            )  # uses PLANNED lead time
            if level > reorder_point:  # enough stock: do nothing
                continue
            name, unit, vendor, base_price, base_lt = cat.RAW_MATERIALS[raw]  # raw material facts
            price = base_price * (1 + rng.gauss(0, 0.01))  # price with 1% noise
            if raw == i4["material"] and vendor == i4["vendor"] and n >= i4["start_day"]:
                price *= 1 + i4["pct"]  # incident 4: the vendor raises the price
            mean_lt = float(base_lt)  # the vendor's real average lead time
            if vendor == i1["vendor"] and n >= i1["start_day"]:  # incident 1: vendor gets slower
                ramp = min(1.0, (n - i1["start_day"]) / i1["ramp_days"])  # 0 -> 1 over 21 days
                mean_lt += i1["extra_days"] * ramp  # up to +9 days
            real_lt = max(2, round(rng.gauss(mean_lt, 1.5)))  # actual lead time of THIS order
            po_counter += 1  # next purchase order number
            row = {
                "po_id": f"45{po_counter:08d}",
                "po_item": 10,
                "vendor_id": vendor,
                "plant_id": plant,
                "material_id": raw,
                "order_date": today,
                "qty_ordered": lot_qty[key],
                "unit_price": round(price, 3),
                "promised_date": today + timedelta(days=planned_lt[key]),  # PLANNED lead time
                "goods_receipt_date": None,
                "gr_posting_date": None,
                "qty_received": None,
                "batch_id": None,
            }
            po_rows.append(row)  # keep the row (it gets filled in at receipt)
            on_order[key] += lot_qty[key]  # now on order
            arrive_day = n + real_lt  # day number of arrival
            batch = f"B{raw}{plant}{arrive_day:04d}"  # batch label
            arrivals.setdefault(arrive_day, []).append(
                {"key": key, "row": row, "qty": lot_qty[key], "batch": batch}
            )

        # ---- 3d. production: new orders join the queue, then start if material is there
        surge = i3["factor"] if i3["start_day"] <= n < i3["start_day"] + i3["length_days"] else 1.0
        if is_workday(today):
            for f, p in cat.FINISHED_PRODUCTS.items():  # one order per product per workday
                factor = surge if f == i3["product"] else 1.0  # only the surge product
                qty = round(
                    p["base_units"] * season(today) * factor * rng.gauss(1, 0.05)
                )  # planned units
                order_counter += 1  # next order number
                queues[p["plant"]].append(
                    {
                        "order_id": f"10{order_counter:08d}",
                        "product": f,
                        "qty": qty,
                        "created": today,
                    }
                )
        for plant, _ in cat.PLANTS:  # try to start waiting orders, oldest first
            queue = queues[plant]
            while queue and is_workday(today):
                order = queue[0]  # the order at the head of the line
                needs = {raw: order["qty"] * q for raw, q in per_unit[order["product"]].items()}
                short = [
                    raw
                    for raw, need in needs.items()
                    if sum(b[1] for b in stock[(plant, raw)]) < need
                ]
                if short:  # not enough material: this order (and the line behind it) waits
                    if (
                        (today - order["created"]).days == 0
                        or not truth_blocked
                        or truth_blocked[-1][0] != order["order_id"]
                    ):
                        truth_blocked.append(
                            (order["order_id"], short[0], today)
                        )  # truth: what blocks it
                    break
                queue.pop(0)  # the order starts now
                p = cat.FINISHED_PRODUCTS[order["product"]]  # product facts
                material_cost, key_batch = 0.0, None  # cost so far, batch of the key raw
                for raw, need in needs.items():  # take material, oldest batch first (FIFO)
                    while need > 1e-9:
                        batch = stock[(plant, raw)][0]  # oldest batch
                        take = min(need, batch[1])  # take what we need or what is left
                        cons_rows.append(
                            {
                                "order_id": order["order_id"],
                                "material_id": raw,
                                "batch_id": batch[0],
                                "qty": round(take, 3),
                                "unit_cost": round(batch[2], 3),
                                "posting_date": today,
                            }
                        )
                        material_cost += take * batch[2]  # cost of this slice
                        if raw == p["key_raw"] and key_batch is None:
                            key_batch = batch[0]  # the first batch of the key raw
                        batch[1] -= take  # less in this batch
                        need -= take
                        if batch[1] <= 1e-9:
                            stock[(plant, raw)].popleft()  # batch used up
                bad = key_batch in bad_batches  # was the bad batch used?
                if bad and first_bad_use is None:
                    first_bad_use = today  # the day the problem started to show
                scrap_rate = max(
                    0.0, rng.gauss(0.07, 0.01) if bad else rng.gauss(p["base_scrap"], 0.004)
                )
                good = round(order["qty"] * (1 - scrap_rate))  # units that pass
                finish = today + timedelta(days=1)  # takes one day
                eff = rng.gauss(1, 0.03)  # daily efficiency noise
                labour = order["qty"] * p["labour_h"] * cat.LABOUR_RATE * eff  # labour cost
                machine = order["qty"] * p["machine_h"] * cat.MACHINE_RATE * eff  # machine cost
                prod_rows.append(
                    {
                        "order_id": order["order_id"],
                        "material_id": order["product"],
                        "plant_id": plant,
                        "line_id": f"{plant}-L{1 if order['product'] in ('F01', 'F02', 'F04') else 2}",
                        "planned_start": order["created"],
                        "planned_finish": order["created"] + timedelta(days=1),
                        "actual_start": today,
                        "actual_finish": finish,
                        "qty_started": order["qty"],
                        "qty_good": good,
                        "qty_scrap": order["qty"] - good,
                        "key_batch_id": key_batch,
                    }
                )
                cost_rows.append(
                    {
                        "order_id": order["order_id"],
                        "material_cost": round(material_cost, 2),
                        "labour_cost": round(labour, 2),
                        "machine_cost": round(machine, 2),
                    }
                )
                fg_arrivals.setdefault(n + 1, {}).setdefault(
                    order["product"], 0
                )  # finished goods arrive tomorrow
                fg_arrivals[n + 1][order["product"]] += good

        # ---- 3e. sales orders arrive and deliveries are shipped
        for f, qty_in in fg_arrivals.pop(n, {}).items():
            fg_stock[f] += qty_in  # finished goods come in
        if is_workday(today):
            for f, p in cat.FINISHED_PRODUCTS.items():  # new customer demand
                factor = surge if f == i3["product"] else 1.0
                total = (
                    p["base_units"] * season(today) * factor * rng.gauss(1, 0.08)
                )  # demand today
                for _ in range(4):  # split into 4 customer orders
                    sales_counter += 1
                    open_sales.append(
                        {
                            "sales_order_id": f"60{sales_counter:08d}",
                            "customer_id": rng.choice(customers),
                            "material_id": f,
                            "qty": max(1, round(total / 4)),
                            "order_date": today,
                            "requested_date": today + timedelta(days=7),
                        }
                    )
            open_sales.sort(key=lambda s: s["requested_date"])  # most urgent first
            still_open = []
            for s in open_sales:  # try to ship every open order
                if (
                    i7
                    and s["customer_id"] == i7["customer"]
                    and day_date(i7["from_day"]) <= s["order_date"] <= day_date(i7["to_day"])
                    and n < i7["release_day"]
                ):
                    still_open.append(s)  # incident 7: this customer's order is held, it waits
                    continue
                if fg_stock[s["material_id"]] >= s["qty"]:
                    fg_stock[s["material_id"]] -= s["qty"]  # take from finished stock
                    deliv_counter += 1
                    carrier = CARRIERS[int(s["customer_id"][1:]) % len(CARRIERS)]  # each customer is served by one carrier
                    transit = max(1, BASE_TRANSIT[carrier] + (deliv_counter * 7919) % 3 - 1)  # days on the road, a little different each time, no random numbers
                    freight = s["qty"] * 0.35 * rng.gauss(1, 0.1)
                    if i8 and carrier == i8["carrier"] and i8["from_day"] <= n <= i8["to_day"]:
                        transit += i8["extra_days"]  # incident 8: this carrier is slower
                    if i9 and carrier == i9["carrier"] and i9["from_day"] <= n <= i9["to_day"]:
                        freight *= i9["factor"]  # incident 9: this carrier charges more per unit
                    deliv_rows.append(
                        {
                            "delivery_id": f"80{deliv_counter:08d}",
                            "sales_order_id": s["sales_order_id"],
                            "ship_date": today,
                            "qty_shipped": s["qty"],
                            "freight_cost": round(freight, 2),
                            "carrier": carrier,
                            "delivery_date": today + timedelta(days=transit),
                        }
                    )
                    sales_rows.append(s)  # the order is done
                else:
                    still_open.append(s)  # it waits for stock
            open_sales = still_open
        # ---- 3f. end of day: a snapshot of raw material stock
        for key in combos:
            snap_rows.append(
                {
                    "snapshot_date": today,
                    "plant_id": key[0],
                    "material_id": key[1],
                    "stock_qty": round(sum(b[1] for b in stock[key]), 1),
                }
            )

    # unshipped orders at the end still belong to the sales table
    sales_rows.extend(open_sales)

    # ---- 4. master data tables --------------------------------------------
    materials = [
        {
            "material_id": r,
            "material_name": v[0],
            "material_type": "RAW",
            "unit": v[1],
            "created_date": start,
        }
        for r, v in cat.RAW_MATERIALS.items()
    ]
    materials += [
        {
            "material_id": s,
            "material_name": v[0],
            "material_type": "SUB",
            "unit": "pcs",
            "created_date": start,
        }
        for s, v in cat.SUB_ASSEMBLIES.items()
    ]
    materials += [
        {
            "material_id": f,
            "material_name": v["name"],
            "material_type": "FIN",
            "unit": "pcs",
            "created_date": start,
        }
        for f, v in cat.FINISHED_PRODUCTS.items()
    ]
    bom = []  # the bill of materials, level by level
    for f, p in cat.FINISHED_PRODUCTS.items():
        for part, q in p["parts"].items():
            bom.append(
                {
                    "parent_material_id": f,
                    "child_material_id": part,
                    "qty_per_parent": q,
                    "level": 1,
                }
            )
    for s, (_, parts) in cat.SUB_ASSEMBLIES.items():
        for part, q in parts.items():
            bom.append(
                {
                    "parent_material_id": s,
                    "child_material_id": part,
                    "qty_per_parent": q,
                    "level": 2,
                }
            )
    tables = {
        "plants": pd.DataFrame(cat.PLANTS, columns=["plant_id", "plant_name"]),
        "vendors": pd.DataFrame(cat.VENDORS, columns=["vendor_id", "vendor_name", "country"]),
        "materials": pd.DataFrame(materials),
        "bom": pd.DataFrame(bom),
        "info_records": pd.DataFrame(
            [
                {"vendor_id": v[2], "material_id": r, "base_price": v[3], "base_lead_days": v[4]}
                for r, v in cat.RAW_MATERIALS.items()
            ]
        ),
        "material_plant": pd.DataFrame(
            [
                {
                    "material_id": k[1],
                    "plant_id": k[0],
                    "planned_lead_time_days": planned_lt[k],
                    "safety_stock_qty": safety_qty[k],
                    "lot_size_qty": lot_qty[k],
                }
                for k in combos
            ]
        ),
        "material_changes": pd.DataFrame(changes),
        "customers": pd.DataFrame(
            [
                {
                    "customer_id": c,
                    "customer_name": f"Customer {c[1:]}",
                    "country": "DE",
                    "contact_name": f"Contact {c[1:]}",
                    "contact_email": f"contact{c[1:]}@example.test",
                }
                for c in customers
            ]
        ),
        "purchase_orders": pd.DataFrame(po_rows),
        "inspection_lots": pd.DataFrame(insp_rows),
        "production_orders": pd.DataFrame(prod_rows),
        "consumption": pd.DataFrame(cons_rows),
        "production_costs": pd.DataFrame(cost_rows),
        "sales_orders": pd.DataFrame(sales_rows),
        "deliveries": pd.DataFrame(deliv_rows),
        "stock_snapshot": pd.DataFrame(snap_rows),
    }
    # ---- 5. realistic mess: a few exact duplicate purchase rows ------------
    po = tables["purchase_orders"]
    duplicates = po.sample(frac=0.006, random_state=seed)  # about 0.6% of rows
    tables["purchase_orders"] = pd.concat([po, duplicates], ignore_index=True)

    # ---- 6. the answer key: what we planted --------------------------------
    i3_raws = sorted(
        {
            raw
            for (plant, raw) in combos
            if plant == cat.FINISHED_PRODUCTS[i3["product"]]["plant"]
            and raw in per_unit[i3["product"]]
        }
    )
    i2_start = first_bad_use or day_date(i2["recv_from_day"])  # when scrap first rose
    key_rows = [
        {
            "incident_id": "I1",
            "incident_type": "SUPPLIER_LEADTIME_DRIFT",
            "start_date": day_date(i1["start_day"]),
            "window_end": day_date(i1["start_day"] + 75),
            "department": "Purchasing",
            "entities": f"{i1['vendor']};"
            + ";".join(r for r, v in cat.RAW_MATERIALS.items() if v[2] == i1["vendor"]),
            "expected_alert_type": "LEADTIME_DRIFT",
            "true_cause": f"Vendor {i1['vendor']} became {i1['extra_days']} days slower over {i1['ramp_days']} days",
        },
        {
            "incident_id": "I2",
            "incident_type": "SCRAP_SPIKE",
            "start_date": i2_start,
            "window_end": i2_start + timedelta(days=45),
            "department": "Production",
            "entities": f"{i2['vendor']};{i2['material']};"
            + ";".join(
                f for f, p in cat.FINISHED_PRODUCTS.items() if p["key_raw"] == i2["material"]
            ),
            "expected_alert_type": "SCRAP_SPIKE",
            "true_cause": f"Batches of {i2['material']} from {i2['vendor']} had a 9% defect rate",
        },
        {
            "incident_id": "I3",
            "incident_type": "DEMAND_SURGE",
            "start_date": day_date(i3["start_day"]),
            "window_end": day_date(i3["start_day"] + i3["length_days"] + 14),
            "department": "Logistics",
            "entities": f"{i3['product']};{cat.FINISHED_PRODUCTS[i3['product']]['plant']};"
            + ";".join(i3_raws),
            "expected_alert_type": "STOCK_COVER_BREACH",
            "true_cause": f"Demand for {i3['product']} rose {int((i3['factor'] - 1) * 100)}% for {i3['length_days']} days",
        },
        {
            "incident_id": "I4",
            "incident_type": "PRICE_JUMP",
            "start_date": day_date(i4["start_day"]),
            "window_end": day_date(i4["start_day"] + 60),
            "department": "Purchasing",
            "entities": f"{i4['vendor']};{i4['material']}",
            "expected_alert_type": "PRICE_JUMP",
            "true_cause": f"Vendor {i4['vendor']} raised the price of {i4['material']} by {int(i4['pct'] * 100)}%",
        },
        {
            "incident_id": "I5",
            "incident_type": "MASTER_DATA_LEADTIME",
            "start_date": day_date(i5["start_day"]),
            "window_end": day_date(i5["start_day"] + 90),
            "department": "Purchasing",
            "entities": f"{i5['plant']};{i5['material']}",
            "expected_alert_type": "MASTER_DATA_LEADTIME_GAP",
            "true_cause": f"Planned lead time of {i5['material']} at {i5['plant']} was typed as {i5['wrong_days']} days",
        },
    ]
    if i6:  # incident 6: short deliveries from one vendor
        key_rows.append(
            {
                "incident_id": "I6",
                "incident_type": "SHORT_SHIPMENT",
                "start_date": day_date(i6["from_day"]),
                "window_end": day_date(i6["to_day"]),
                "department": "Purchasing",
                "entities": i6["vendor"],
                "expected_alert_type": "",
                "true_cause": f"Vendor {i6['vendor']} delivered only {i6['share']:.0%} of the ordered quantity",
            }
        )
    if i7:  # incident 7: one customer's orders are held
        key_rows.append(
            {
                "incident_id": "I7",
                "incident_type": "CUSTOMER_HOLD",
                "start_date": day_date(i7["from_day"] + 7),  # the first due date that is affected
                "window_end": day_date(i7["release_day"]),
                "department": "Logistics",
                "entities": i7["customer"],
                "expected_alert_type": "",
                "true_cause": f"Orders of customer {i7['customer']} placed from day {i7['from_day']} to {i7['to_day']} were held until day {i7['release_day']}",
            }
        )
    if i8:  # incident 8: one carrier is slower
        key_rows.append(
            {
                "incident_id": "I8",
                "incident_type": "CARRIER_DELAY",
                "start_date": day_date(i8["from_day"]),
                "window_end": day_date(i8["to_day"]),
                "department": "Logistics",
                "entities": i8["carrier"],
                "expected_alert_type": "CARRIER_DELAY",
                "true_cause": f"Carrier {i8['carrier']} took {i8['extra_days']} days longer to deliver",
            }
        )
    if i9:  # incident 9: one carrier charges more per unit
        key_rows.append(
            {
                "incident_id": "I9",
                "incident_type": "FREIGHT_JUMP",
                "start_date": day_date(i9["from_day"]),
                "window_end": day_date(i9["to_day"]),
                "department": "Logistics",
                "entities": i9["carrier"],
                "expected_alert_type": "FREIGHT_COST_JUMP",
                "true_cause": f"Carrier {i9['carrier']} raised its freight cost per unit by {i9['factor'] - 1:.0%}",
            }
        )
    i10, i11, i12 = plan.get("I10"), plan.get("I11"), plan.get("I12")
    if i10:  # incident 10: a line keeps breaking down (demonstration data)
        key_rows.append(
            {
                "incident_id": "I10",
                "incident_type": "MACHINE_BREAKDOWNS",
                "start_date": day_date(i10["from_day"]),
                "window_end": day_date(i10["to_day"]),
                "department": "Production",
                "entities": i10["line"],
                "expected_alert_type": "BREAKDOWN_SPIKE",
                "true_cause": f"Line {i10['line']} broke down every {i10['every']} days for {i10['to_day'] - i10['from_day']} days",
            }
        )
    if i11:  # incident 11: the inspections of one area are not done (demonstration data)
        key_rows.append(
            {
                "incident_id": "I11",
                "incident_type": "INSPECTION_LAPSE",
                "start_date": day_date(i11["from_day"]),
                "window_end": day_date(i11["to_day"]),
                "department": "Production",
                "entities": f"{i11['plant']}|{i11['area']}",
                "expected_alert_type": "INSPECTION_OVERDUE",
                "true_cause": f"The safety inspections of {i11['area']} in plant {i11['plant']} due from day {i11['from_day']} to day {i11['to_day']} were not done",
            }
        )
    if i12:  # incident 12: a cluster of near-misses in one area (demonstration data)
        key_rows.append(
            {
                "incident_id": "I12",
                "incident_type": "NEAR_MISS_CLUSTER",
                "start_date": day_date(i12["from_day"]),
                "window_end": day_date(i12["to_day"]),
                "department": "Production",
                "entities": f"{i12['plant']}|{i12['area']}",
                "expected_alert_type": "NEAR_MISS_SPIKE",
                "true_cause": f"A cluster of near-misses in {i12['area']} in plant {i12['plant']}",
            }
        )
    # Downstream effects: a real "stock low" alert caused by an incident is NOT a false alarm.
    # I1: a slow vendor empties the stock of its materials. I5: a wrong lead time empties its material.
    effects = {
        "I1": [f"{pl}|{raw}" for (pl, raw) in combos if cat.RAW_MATERIALS[raw][2] == i1["vendor"]],
        "I5": [f"{i5['plant']}|{i5['material']}"],
    }
    for row in key_rows:  # add two columns to every answer key row
        row["effect_entities"] = ";".join(effects.get(row["incident_id"], []))  # e.g. P2|R06
        row["effect_alert_type"] = "STOCK_COVER_BREACH" if row["incident_id"] in effects else ""
    tables["_truth_blocked"] = pd.DataFrame(
        truth_blocked, columns=["order_id", "blocked_by", "day"]
    )
    tables.update(demonstration_tables(start, cat.TOTAL_DAYS, [p for p, _ in cat.PLANTS], plan))  # invented maintenance and safety data (see its docstring)
    return tables, key_rows


def write_dataset(
    dataset: str, seed: int, data_dir: Path, key_dir: Path, plan: dict | None = None
) -> Path:
    """Simulate one dataset and write its DuckDB file and its answer key."""
    tables, key_rows = simulate(dataset, seed, plan)  # run the factory
    data_dir.mkdir(parents=True, exist_ok=True)  # make sure the folder exists
    db_path = data_dir / f"ebike_{dataset}.duckdb"  # e.g. data/ebike_dev.duckdb
    if db_path.exists():
        db_path.unlink()  # start from an empty file
    con = duckdb.connect(str(db_path))  # open for writing
    for name, frame in tables.items():  # one table per DataFrame
        if name.startswith("_"):
            continue  # names starting with _ are for tests only
        con.register("tmp_frame", frame)  # let DuckDB see the DataFrame
        con.execute(f"CREATE TABLE {name} AS SELECT * FROM tmp_frame")  # copy it into a real table
        con.unregister("tmp_frame")
    con.close()
    key_path = key_dir / f"answer_key_{dataset}.csv"  # the answer key file
    with open(key_path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(key_rows[0].keys()))
        writer.writeheader()  # first line: column names
        writer.writerows(key_rows)  # one line per incident
    return db_path


if __name__ == "__main__":  # only when run as a script
    here = Path(__file__).resolve().parent  # datasets/ebike
    for name, seed in (("dev", 42), ("heldout", 7), ("validation", 2026)):  # three datasets, three seeds
        path = write_dataset(name, seed, PROJECT_ROOT / "data", here)  # write all of them
        print("wrote", path)  # tell the user
