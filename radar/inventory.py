# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
radar/inventory.py - is the safety stock right? and where is there too much stock? (plain code; the numbers come from code)

THE SAFETY STOCK THE DATA SUPPORTS, for every stock (plant and material), on the as-of day:
    needed = Z x sqrt( L x s_d^2  +  d^2 x s_L^2 )
    d    the mean daily use over the last USAGE_DAYS days, zero days included (consumption posted on or before the as-of day, by the plant of the production order)
    s_d  the standard deviation of that daily use (population: the 60 days are the whole picture)
    L    the usual lead time in days: the median of the last 5 received orders of this stock (the planned lead time if fewer than 3 were received)
    s_L  the standard deviation of the lead time of the last 8 received orders (0 if fewer than 3 were received)
    Z    1.65, a 95% service level
The first term is the use varying during the lead time; the second is the lead time varying while the use goes on.

THE ADVICE (settings chosen before the advice was measured, evaluation/simulation_targets.py INVENTORY):
    RAISE    the safety stock now is below RAISE_BELOW (0.75) times what is needed
    TRIM     the safety stock now is more than TRIM_ABOVE (2.0) times what is needed
    EXCESS   the stock on hand is more than LOTS_ABOVE (2) lots above the safety stock (a one-time over-stock, not a setting)
Only what was known on the as-of day is used.

WHAT IT IS AND IS NOT. A standard formula applied to the data; the evaluation checks that stocks it says to raise really see more late production starts afterwards, and stocks it says
hold too much see fewer. It does not know about price, shelf life, space or service promises, and changing a safety stock is a master data decision for a person.
"""

import math
import statistics

import pandas as pd

from radar.purchasing import count_of

Z = 1.65
USAGE_DAYS = 60
RAISE_BELOW = 0.75
TRIM_ABOVE = 2.0
LOTS_ABOVE = 2


def _usage(tables: dict, as_of: pd.Timestamp) -> dict:
    """(plant, material) -> the list of daily use over the last USAGE_DAYS days (zero days included), oldest first."""
    cons = tables["consumption"]
    start = as_of - pd.Timedelta(days=USAGE_DAYS)
    cons = cons[(cons["posting_date"] <= as_of) & (cons["posting_date"] > start)]
    plants = tables["production_orders"].set_index("order_id")["plant_id"]
    cons = cons.assign(plant_id=cons["order_id"].map(plants))
    per_day = cons.groupby(["plant_id", "material_id", "posting_date"])["qty"].sum()
    days = [start + pd.Timedelta(days=n) for n in range(1, USAGE_DAYS + 1)]
    out: dict = {}
    for (plant, material), group in per_day.groupby(level=[0, 1]):
        by_day = {d: float(q) for (_, _, d), q in group.items()}
        out[(plant, material)] = [by_day.get(d, 0.0) for d in days]
    return out


def _leads(tables: dict, as_of: pd.Timestamp, plant: str, material: str) -> list[int]:
    """The lead times (days) of the received orders of a stock, oldest first, as known on the as-of day."""
    po = tables["purchase_orders"]
    got = po[
        (po["plant_id"] == plant)
        & (po["material_id"] == material)
        & (po["order_date"] <= as_of)
        & po["goods_receipt_date"].notna()
        & po["gr_posting_date"].notna()
        & (po["gr_posting_date"] <= as_of)
    ]
    got = got.sort_values(["order_date", "po_id", "po_item"])
    return [int((r.goods_receipt_date - r.order_date).days) for r in got.itertuples()]


def needed_safety_stock(
    daily_use: list[float], leads: list[int], planned_lead: int
) -> tuple[float, float, int, float]:
    """(needed safety stock, mean daily use d, lead time L, lead time spread s_L) from the daily use and the lead times of the received orders."""
    d = sum(daily_use) / len(daily_use)
    s_d = math.sqrt(sum((x - d) ** 2 for x in daily_use) / len(daily_use))
    lead = float(statistics.median(leads[-5:])) if len(leads) >= 3 else float(planned_lead)
    s_l = statistics.pstdev(leads[-8:]) if len(leads) >= 3 else 0.0
    return Z * math.sqrt(lead * s_d**2 + d**2 * s_l**2), d, lead, s_l


def stock_advice(tables: dict, as_of: pd.Timestamp) -> list[dict]:
    """One row per stock: the safety stock now, what is needed, the advice (raise, trim or ok), the stock on hand and whether it is an excess."""
    usage = _usage(tables, as_of)
    snap = tables["stock_snapshot"]
    snap = snap[snap["snapshot_date"] <= as_of]
    latest = snap[snap["snapshot_date"] == snap["snapshot_date"].max()] if len(snap) else snap
    on_hand = {(r.plant_id, r.material_id): float(r.stock_qty) for r in latest.itertuples()}
    rows = []
    for r in tables["material_plant"].sort_values(["plant_id", "material_id"]).itertuples():
        key = (r.plant_id, r.material_id)
        if key not in on_hand:
            continue
        daily = usage.get(key, [0.0] * USAGE_DAYS)
        need, d, lead, s_l = needed_safety_stock(
            daily, _leads(tables, as_of, r.plant_id, r.material_id), int(r.planned_lead_time_days)
        )
        now = float(r.safety_stock_qty)
        advice = "ok"
        if need > 0 and now < RAISE_BELOW * need:
            advice = "raise"
        elif need > 0 and now > TRIM_ABOVE * need:
            advice = "trim"
        rows.append(
            {
                "plant": r.plant_id,
                "material": r.material_id,
                "safety_now": now,
                "safety_needed": round(need, 1),
                "advice": advice,
                "stock_now": on_hand[key],
                "lot": float(r.lot_size_qty),
                "excess": on_hand[key] > now + LOTS_ABOVE * float(r.lot_size_qty),
                "daily_use": round(d, 2),
                "lead_days": lead,
                "lead_spread": round(s_l, 2),
            }
        )
    return rows


def advice_as_text(rows: list[dict], as_of: pd.Timestamp, limit: int = 6) -> str:
    """The advice as plain text for the agent and for people."""
    raise_ = sorted(
        (r for r in rows if r["advice"] == "raise"),
        key=lambda r: r["safety_now"] / max(r["safety_needed"], 0.1),
    )
    trim = sorted(
        (r for r in rows if r["advice"] == "trim"),
        key=lambda r: -r["safety_now"] / max(r["safety_needed"], 0.1),
    )
    excess = sorted(
        (r for r in rows if r["excess"]),
        key=lambda r: -(r["stock_now"] - r["safety_now"]) / max(r["lot"], 1.0),
    )
    head = f"On {as_of:%Y-%m-%d}, of {count_of(len(rows), 'stock')}: {len(raise_)} to raise the safety stock of, {len(trim)} with a safety stock more than {TRIM_ABOVE:g} times what the data needs, and {len(excess)} with more than {LOTS_ABOVE} lots on hand above the safety stock."
    shown = max(1, min(int(limit), 20))
    lines = [head]
    for r in raise_[:shown]:
        lines.append(
            f"- RAISE {r['material']} at {r['plant']}: safety stock {r['safety_now']:g}, the data supports {r['safety_needed']:g} (use {r['daily_use']:g} a day, lead time {r['lead_days']:g} days, spread {r['lead_spread']:g})."
        )
    for r in trim[:shown]:
        lines.append(
            f"- TRIM {r['material']} at {r['plant']}: safety stock {r['safety_now']:g}, the data supports {r['safety_needed']:g}."
        )
    for r in excess[:shown]:
        lines.append(
            f"- EXCESS {r['material']} at {r['plant']}: {r['stock_now']:g} on hand, safety stock {r['safety_now']:g}, lot {r['lot']:g}."
        )
    lines.append(
        "Basis: a standard formula (95% service level, from the daily use and the lead time of the last received orders). It knows nothing of price, shelf life or space; changing a safety stock is a master data decision for a person."
    )
    return "\n".join(lines)


def advice_frame(rows: list[dict]) -> pd.DataFrame:
    """The stocks with advice or excess as a table with plain column names."""
    names = {"raise": "Raise the safety stock", "trim": "Safety stock too high", "ok": "-"}
    return pd.DataFrame(
        [
            {
                "Material": r["material"],
                "Plant": r["plant"],
                "Advice": names[r["advice"]]
                + (" + excess on hand" if r["excess"] and r["advice"] != "ok" else "")
                if r["advice"] != "ok"
                else ("Excess on hand" if r["excess"] else "-"),
                "Safety stock now": r["safety_now"],
                "Data supports": r["safety_needed"],
                "Stock on hand": r["stock_now"],
                "Lot": r["lot"],
                "Use per day": r["daily_use"],
                "Lead time (days)": r["lead_days"],
            }
            for r in rows
            if r["advice"] != "ok" or r["excess"]
        ]
    )
