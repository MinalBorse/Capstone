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

TWO OPTIONS ADDED (2026-11-25; both OFF by default, so the what-if above is unchanged). Why: measured against what really happened in 10 random
factories, the plain calculator warned about a shortage that never came in 69% of its warnings, because it ignores the NEXT orders (this data
orders every 8 to 11 days) and it trusts the promised dates. See radar/runout.py and docs/README_full.md section 12n.
    risk_adjust   each open order arrives when its vendor USUALLY delivers: the promised date plus the vendor's typical lateness
                  (median of its last 8 received orders for this material; never negative)
    replenish     the usual ordering rhythm continues: further orders are placed as often and as large as the last ones, and arrive after the usual lead time
Everything is judged only on what was known on the as-of day.
"""

import pandas as pd

from radar.purchasing import as_timestamp

HORIZON_DAYS = 60  # look this many days ahead
USAGE_DAYS = 14  # average the use over this many days
MAX_DELAY_DAYS = 60  # a scenario may delay a vendor by 1 to 60 days
LATENESS_HISTORY = 8  # the typical lateness of a vendor: its last 8 received orders
MAX_LATENESS_DAYS = 30  # one very late delivery must not move everything by months
RHYTHM_HISTORY = 8  # the usual ordering rhythm: the last 8 orders of a stock
LEAD_HISTORY = 5  # the usual lead time: the last 5 received orders of a stock


def typical_lateness_days(tables: dict, as_of: pd.Timestamp, vendor_id: str, material: str) -> int:
    """How many days AFTER the promised date this vendor usually delivers this material (whole days, never negative, 0 if unknown).
    The median of its last 8 received orders; with fewer than 3 for this material, the vendor's other materials are used. Only receipts
    posted on or before the as-of day count."""
    po = tables["purchase_orders"]
    got = po[
        (po["vendor_id"] == vendor_id)
        & po["gr_posting_date"].notna()
        & (po["gr_posting_date"] <= as_of)
        & po["goods_receipt_date"].notna()
        & po["promised_date"].notna()
    ]
    same = got[got["material_id"] == material]
    use = same if len(same) >= 3 else got
    if len(use) < 3:
        return 0
    recent = use.sort_values("goods_receipt_date").tail(LATENESS_HISTORY)
    late = (recent["goods_receipt_date"] - recent["promised_date"]).dt.days
    return int(min(max(round(float(late.median())), 0), MAX_LATENESS_DAYS))


def usual_rhythm(tables: dict, as_of: pd.Timestamp, plant: str, material: str):
    """How this stock is usually replenished: (days between orders, usual quantity, usual lead time in days, date of the last order), or None
    when there is too little history (fewer than 4 orders, or fewer than 3 received ones)."""
    po = tables["purchase_orders"]
    placed = po[
        (po["plant_id"] == plant) & (po["material_id"] == material) & (po["order_date"] <= as_of)
    ].sort_values("order_date")
    if len(placed) < 4:
        return None
    recent = placed.tail(RHYTHM_HISTORY)
    gaps = recent["order_date"].diff().dt.days.dropna()
    got = placed[
        placed["gr_posting_date"].notna()
        & (placed["gr_posting_date"] <= as_of)
        & placed["goods_receipt_date"].notna()
    ].tail(LEAD_HISTORY)
    if gaps.empty or len(got) < 3:
        return None
    gap = max(int(round(float(gaps.median()))), 1)
    lead = max(
        int(round(float((got["goods_receipt_date"] - got["order_date"]).dt.days.median()))), 1
    )
    return gap, float(recent["qty_ordered"].median()), lead, placed["order_date"].iloc[-1]


def projection(
    tables: dict,
    as_of: pd.Timestamp,
    plant: str,
    material: str,
    delay_days: int = 0,
    vendor_id: str | None = None,
    horizon: int = HORIZON_DAYS,
    risk_adjust: bool = False,
    replenish: bool = False,
) -> dict | None:
    """Project the stock of one material at one plant. Returns None if there is no stock data for it.
    risk_adjust and replenish are explained at the top of this file; both are off by default."""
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
    usual_late = {}  # vendor -> its typical lateness in days (only worked out when risk_adjust is on)
    for row in open_orders.itertuples():
        shift = delay_days if (vendor_id is not None and row.vendor_id == vendor_id) else 0
        if risk_adjust and row.vendor_id not in usual_late:
            usual_late[row.vendor_id] = typical_lateness_days(
                tables, as_of, row.vendor_id, material
            )
        extra = usual_late.get(row.vendor_id, 0)  # 0 unless risk_adjust is on
        arrive = max(
            (row.promised_date + pd.Timedelta(days=shift + extra) - as_of).days, 1
        )  # at the earliest tomorrow
        arrivals[arrive] = arrivals.get(arrive, 0.0) + float(row.qty_ordered)
    if replenish:  # the usual ordering rhythm continues: more orders will be placed and will arrive
        rhythm = usual_rhythm(tables, as_of, plant, material)
        if rhythm is not None:
            gap, usual_qty, lead, last_order = rhythm
            order_day = max(
                (last_order + pd.Timedelta(days=gap) - as_of).days, 1
            )  # an order that is due now is placed tomorrow
            while order_day + lead <= horizon:
                arrivals[order_day + lead] = arrivals.get(order_day + lead, 0.0) + usual_qty
                order_day += gap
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
        "arrival_basis": "promised date"
        if not risk_adjust
        else (
            "promised date plus usual lateness"
            if not replenish
            else "promised date plus usual lateness, and the usual ordering rhythm"
        ),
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
        "_stock": stock,  # the raw numbers, so radar/runout.py can re-run the same arithmetic with a warning margin or a higher use
        "_usage": usage,
        "_safety": safety,
        "_arrivals": dict(arrivals),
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
