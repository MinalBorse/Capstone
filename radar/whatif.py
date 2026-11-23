# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
radar/whatif.py - "what if this vendor is N days late?" in plain code.

THE MODEL (deliberately simple, and written down so nobody mistakes it for a forecast)
    start       the stock on the as-of day (stock_snapshot)
    usage       the average daily use of the last 14 days at that plant
    arrivals    every open purchase order arrives on its PROMISED date. An order whose promise is
                already past arrives the next day (an assumption: we do not know better)
    each day    first the arrivals are added, then one day of use is taken away
    result      the first day the stock is below the safety stock, and the first day it is below zero
    scenario    the same, with every open order of one vendor delayed by N days
It does not model new orders: it asks "what happens if nothing else changes?". It is a calculator,
not a prediction. The numbers come from code; the agent only runs it and explains.
"""

import pandas as pd

from radar.purchasing import as_timestamp

HORIZON_DAYS = 60  # look this many days ahead
USAGE_DAYS = 14  # average the use over this many days
MAX_DELAY_DAYS = 60  # a scenario may delay a vendor by 1 to 60 days


def projection(
    tables: dict,
    as_of: pd.Timestamp,
    plant: str,
    material: str,
    delay_days: int = 0,
    vendor_id: str | None = None,
    horizon: int = HORIZON_DAYS,
) -> dict | None:
    """Project the stock of one material at one plant. Returns None if there is no stock data for it."""
    snap = tables["stock_snapshot"]
    snap = snap[
        (snap["plant_id"] == plant)
        & (snap["material_id"] == material)
        & (snap["snapshot_date"] <= as_of)
    ]
    if snap.empty:
        return None
    stock = float(snap.sort_values("snapshot_date").iloc[-1]["stock_qty"])
    orders = tables["production_orders"][["order_id", "plant_id"]]
    cons = tables["consumption"].merge(orders, on="order_id")  # which plant used it
    used = cons[
        (cons["plant_id"] == plant)
        & (cons["material_id"] == material)
        & (cons["posting_date"] <= as_of)
        & (cons["posting_date"] > as_of - pd.Timedelta(days=USAGE_DAYS))
    ]["qty"].sum()
    usage = float(used) / USAGE_DAYS
    safety_rows = tables["material_plant"][
        (tables["material_plant"]["plant_id"] == plant)
        & (tables["material_plant"]["material_id"] == material)
    ]
    safety = float(safety_rows["safety_stock_qty"].iloc[0]) if len(safety_rows) else 0.0
    po = tables["purchase_orders"]
    placed = po[
        (po["plant_id"] == plant) & (po["material_id"] == material) & (po["order_date"] <= as_of)
    ]
    received = placed["gr_posting_date"].notna() & (placed["gr_posting_date"] <= as_of)
    open_orders = placed[~received & placed["promised_date"].notna()]
    arrivals = {}  # day number -> quantity arriving
    for row in open_orders.itertuples():
        shift = delay_days if (vendor_id is not None and row.vendor_id == vendor_id) else 0
        arrive = max(
            (row.promised_date + pd.Timedelta(days=shift) - as_of).days, 1
        )  # at the earliest tomorrow
        arrivals[arrive] = arrivals.get(arrive, 0.0) + float(row.qty_ordered)
    below_safety = stockout = None
    level = stock
    last_arrival = max(arrivals) if arrivals else horizon  # the day the last open order arrives
    lowest, lowest_day = level, 0  # the lowest stock until then: this is where a delay really hurts
    for day in range(1, horizon + 1):
        level += arrivals.get(day, 0.0)  # arrivals first
        level -= usage  # then one day of use
        if day <= min(last_arrival, horizon) and level < lowest:
            lowest, lowest_day = level, day
        if below_safety is None and level < safety:
            below_safety = day
        if stockout is None and level < 0:
            stockout = day
    return {
        "plant_id": plant,
        "material_id": material,
        "stock_now": round(stock, 1),
        "daily_usage": round(usage, 1),
        "safety_stock": round(safety, 1),
        "open_orders": int(len(open_orders)),
        "days_of_cover": None if usage == 0 else round(stock / usage, 1),
        "first_below_safety": None
        if below_safety is None
        else f"{as_of + pd.Timedelta(days=below_safety):%Y-%m-%d}",
        "first_stockout": None
        if stockout is None
        else f"{as_of + pd.Timedelta(days=stockout):%Y-%m-%d}",
        "lowest_stock": round(lowest, 1),
        "lowest_stock_date": f"{as_of + pd.Timedelta(days=lowest_day):%Y-%m-%d}",
        "_stockout_day": stockout,
        "_safety_day": below_safety,
        "_lowest": lowest,
    }


def what_if_vendor_delay(
    tables: dict, as_of: pd.Timestamp, vendor_id: str, delay_days: int
) -> dict:
    """Baseline against 'every open order of this vendor is delayed by delay_days', for each material it supplies."""
    if vendor_id not in set(tables["vendors"]["vendor_id"]):
        return {"error": f"There is no vendor '{vendor_id}'."}
    if not 1 <= delay_days <= MAX_DELAY_DAYS:
        return {"error": f"Use a delay between 1 and {MAX_DELAY_DAYS} days."}
    po = tables["purchase_orders"]
    combos = sorted(
        {(r.plant_id, r.material_id) for r in po[po["vendor_id"] == vendor_id].itertuples()}
    )
    rows = []
    for plant, material in combos:
        base = projection(tables, as_of, plant, material)
        scenario = projection(tables, as_of, plant, material, delay_days, vendor_id)
        if base is None or scenario is None:
            continue
        b, s = base["_stockout_day"], scenario["_stockout_day"]
        if s is not None and b is None:
            effect = "NEW stock-out"
        elif s is not None and b is not None and s < b:
            effect = f"stock-out {b - s} days earlier"
        elif scenario["_lowest"] < scenario["safety_stock"] <= base["_lowest"]:
            effect = "NEW safety-stock breach"
        elif scenario["_lowest"] < base["_lowest"] - 0.01 * max(abs(base["_lowest"]), 1.0):
            effect = f"tighter: lowest stock {base['lowest_stock']} -> {scenario['lowest_stock']}"
        else:
            effect = "no change"
        rows.append(
            {
                "plant_id": plant,
                "material_id": material,
                "stock_now": base["stock_now"],
                "daily_usage": base["daily_usage"],
                "baseline_stockout": base["first_stockout"],
                "scenario_stockout": scenario["first_stockout"],
                "baseline_below_safety": base["first_below_safety"],
                "scenario_below_safety": scenario["first_below_safety"],
                "baseline_lowest": base["lowest_stock"],
                "scenario_lowest": scenario["lowest_stock"],
                "safety_stock": base["safety_stock"],
                "open_orders": base["open_orders"],
                "effect": effect,
            }
        )
    worse = [r for r in rows if r["effect"] != "no change"]
    return {
        "vendor_id": vendor_id,
        "delay_days": delay_days,
        "as_of": f"{as_of:%Y-%m-%d}",
        "rows": rows,
        "materials_checked": len(rows),
        "materials_hurt": len(worse),
    }


def what_if_as_text(result: dict) -> str:
    """A short text version for the agent and for people."""
    if "error" in result:
        return "ERROR: " + result["error"]
    lines = [
        f"What if vendor {result['vendor_id']} delivers {result['delay_days']} days late? (as of {result['as_of']}, next {HORIZON_DAYS} days, "
        "open orders only, no new orders)"
    ]
    for r in result["rows"]:
        lines.append(
            f"- {r['material_id']} at {r['plant_id']}: stock {r['stock_now']}, use {r['daily_usage']}/day, {r['open_orders']} open orders. "
            f"Stock-out: {r['baseline_stockout'] or 'none'} now, {r['scenario_stockout'] or 'none'} in the scenario. "
            f"Lowest stock while orders are open: {r['baseline_lowest']} now, {r['scenario_lowest']} in the scenario (safety stock {r['safety_stock']}). "
            f"Effect: {r['effect']}."
        )
    lines.append(
        f"{result['materials_hurt']} of {result['materials_checked']} materials get worse."
    )
    return "\n".join(lines)


def scenarios_as_text(scenarios: list[dict]) -> str:
    """The scenarios kept in the agent's state, side by side."""
    if not scenarios:
        return "No scenarios have been run in this conversation yet."
    return "\n".join(
        f"#{i} vendor {s['vendor_id']} +{s['delay_days']} days (as of {s['as_of']}): {s['materials_hurt']} of {s['materials_checked']} "
        f"materials get worse; worst: {s['worst']}"
        for i, s in enumerate(scenarios, start=1)
    )


def worst_effect(result: dict) -> str:
    """The most serious line of a scenario, for the comparison table."""
    rank = {"NEW stock-out": 0, "stock-out": 1, "NEW safety-stock breach": 2, "tighter": 3}
    hurt = [r for r in result["rows"] if r["effect"] != "no change"]
    if not hurt:
        return "none"
    worst = min(
        hurt,
        key=lambda r: (
            min((v for k, v in rank.items() if r["effect"].startswith(k)), default=9),
            r["scenario_lowest"],
        ),
    )
    return f"{worst['material_id']} at {worst['plant_id']} ({worst['effect']})"


def parse_as_of(value: str, default: str) -> pd.Timestamp:
    """The as-of date from the AI (empty means: today in the practice factory)."""
    return as_timestamp(value or default)
