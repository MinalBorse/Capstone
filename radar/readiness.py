# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
radar/readiness.py - are the materials ready for the production orders that start soon? (plain code; the numbers come from code)

THE REQUIREMENT. A production order needs, of every material below its product in the bill of materials (every level, a material on two paths added up),
the quantity per unit of the product times the pieces the order starts. The practice data confirms this: what an order really consumed is within 5% of it in 93% of the rows.

THE LOOK-AHEAD. On the as-of day, take the production orders not yet started that are planned to start in the next HORIZON_DAYS days, plant by plant in the order of their planned start.
For every material the order needs, the stock available to it is: the stock on hand on the as-of day (the latest daily snapshot), plus the open purchase orders for that plant and material
that are promised on or before the order's planned start, minus what the orders planned before it in the same plant have already reserved. An order is SHORT when for some material
what it needs is more than what is available. Only what was known on the as-of day is used.

WHAT IT IS AND IS NOT. In the practice data an order really starts late far more often when it is short (checked against what happened: evaluation/run_readiness_eval.py). It is a warning
for a planner, not a promise: it ignores what orders already running still consume, and a promised delivery can be late. It does not say why a start is late.
"""

import pandas as pd

from radar import impact
from radar.purchasing import count_of

HORIZON_DAYS = 7


def requirement(tables: dict, product: str, pieces: float, kids: dict | None = None) -> dict:
    """material -> the quantity an order of `pieces` of `product` needs, through every level of the bill of materials."""
    return {
        material: per_unit * pieces
        for material, per_unit in impact.bom_closure(tables, product, kids).items()
    }


def not_started(
    tables: dict, as_of: pd.Timestamp, horizon_days: int = HORIZON_DAYS
) -> pd.DataFrame:
    """The production orders not yet started on the as-of day and planned to start in the next `horizon_days` days (an actual start after the as-of day is not yet known)."""
    orders = tables["production_orders"]
    planned = (orders["planned_start"] > as_of) & (
        orders["planned_start"] <= as_of + pd.Timedelta(days=horizon_days)
    )
    unstarted = orders["actual_start"].isna() | (orders["actual_start"] > as_of)
    return orders[planned & unstarted].sort_values(["plant_id", "planned_start", "order_id"])


USAGE_DAYS = 14  # the use of a stock is averaged over its last 14 days
MARGIN = 1.0  # an order is short when what it needs times this margin is more than what will be available (1.0 = strictly short)
MODE = "reserve"  # "usage": stock now + arrivals - the usual use until the start; "reserve": the same, and also minus what earlier orders in the plant reserve


def daily_usage(tables: dict, as_of: pd.Timestamp) -> dict:
    """(plant, material) -> the usual daily use over the last USAGE_DAYS days (consumption posted on or before the as-of day)."""
    cons = tables["consumption"]
    cons = cons[
        (cons["posting_date"] <= as_of)
        & (cons["posting_date"] > as_of - pd.Timedelta(days=USAGE_DAYS))
    ]
    plants = tables["production_orders"].set_index("order_id")["plant_id"]
    cons = cons.assign(plant_id=cons["order_id"].map(plants))
    total = cons.groupby(["plant_id", "material_id"])["qty"].sum() / USAGE_DAYS
    return {key: float(value) for key, value in total.items()}


def look_ahead(tables: dict, as_of: pd.Timestamp, horizon_days: int = HORIZON_DAYS) -> list[dict]:
    """One row per production order planned to start soon: whether it is SHORT, the materials it is short of (and by how much) and the materials already below their safety stock."""
    upcoming = not_started(tables, as_of, horizon_days)
    if upcoming.empty:
        return []
    kids = impact._children(tables)
    snap = tables["stock_snapshot"]
    snap = snap[snap["snapshot_date"] <= as_of]
    latest = snap[snap["snapshot_date"] == snap["snapshot_date"].max()] if len(snap) else snap
    stock = {(r.plant_id, r.material_id): float(r.stock_qty) for r in latest.itertuples()}
    safety = {
        (r.plant_id, r.material_id): float(r.safety_stock_qty)
        for r in tables["material_plant"].itertuples()
    }
    usage = daily_usage(tables, as_of)
    po = tables["purchase_orders"]
    open_po = po[
        (po["order_date"] <= as_of)
        & (po["gr_posting_date"].isna() | (po["gr_posting_date"] > as_of))
    ]
    rows = []
    reserved: dict = {}
    for order in upcoming.itertuples():
        needs = requirement(tables, order.material_id, order.qty_started, kids)
        days = (order.planned_start - as_of).days
        short, low = [], []
        for material in sorted(needs):
            key = (order.plant_id, material)
            if (
                key not in stock
            ):  # no stock is kept for this material at this plant (a sub-assembly made in house, for example)
                continue
            arriving = open_po[
                (open_po["plant_id"] == order.plant_id)
                & (open_po["material_id"] == material)
                & (open_po["promised_date"] <= order.planned_start)
            ]["qty_ordered"].sum()
            available = (
                stock[key]
                + float(arriving)
                - usage.get(key, 0.0) * days
                - (reserved.get(key, 0.0) if MODE == "reserve" else 0.0)
            )
            if needs[material] * MARGIN > available:
                short.append((material, round(needs[material] - max(available, 0.0), 1)))
            if stock[key] < safety.get(key, 0.0):
                low.append(material)
            reserved[key] = reserved.get(key, 0.0) + needs[material]
        rows.append(
            {
                "order_id": order.order_id,
                "product": order.material_id,
                "plant": order.plant_id,
                "planned_start": f"{order.planned_start:%Y-%m-%d}",
                "pieces": int(order.qty_started),
                "short": bool(short),
                "short_of": short,
                "below_safety": low,
                "tier": "short" if short else ("watch" if low else "ready"),
            }
        )
    return rows


def readiness_as_text(
    rows: list[dict], as_of: pd.Timestamp, horizon_days: int = HORIZON_DAYS, limit: int = 8
) -> str:
    """The look-ahead as plain text for the agent and for people."""
    if not rows:
        return f"On {as_of:%Y-%m-%d} no production order is planned to start in the next {count_of(horizon_days, 'day')}."
    short = [r for r in rows if r["tier"] == "short"]
    watch = [r for r in rows if r["tier"] == "watch"]
    head = (
        f"On {as_of:%Y-%m-%d}, {count_of(len(rows), 'production order')} start in the next {count_of(horizon_days, 'day')}; {len(short)} {'is' if len(short) == 1 else 'are'} short of material "
        f"and {len(watch)} more {'has' if len(watch) == 1 else 'have'} a material already below its safety stock (watch)."
    )
    if not short and not watch:
        return (
            head
            + " All the others have the material they need, counting the stock on hand and the purchase orders promised by their start."
        )
    lines = [head]
    shown = max(1, min(int(limit), 30))
    for r in short[:shown]:
        what = ", ".join(f"{m} short by {q:g}" for m, q in r["short_of"])
        lines.append(
            f"- SHORT: order {r['order_id']} ({r['product']} at {r['plant']}, {count_of(r['pieces'], 'piece')}, planned {r['planned_start']}): {what}."
        )
    for r in watch[: max(0, shown - len(short))]:
        lines.append(
            f"- WATCH: order {r['order_id']} ({r['product']} at {r['plant']}, planned {r['planned_start']}): {', '.join(r['below_safety'])} already below the safety stock."
        )
    lines.append(
        "Basis: stock on hand plus purchase orders promised by the start, minus the usual use until then and what earlier orders at the plant reserve. 'Short' is the precise tier; 'watch' catches more late starts but is right less often. A warning, not a promise: a delivery can be late."
    )
    return "\n".join(lines)


def readiness_frame(rows: list[dict]) -> pd.DataFrame:
    """The orders as a table with plain column names."""
    names = {
        "short": "Short of material",
        "watch": "Watch: a material below safety",
        "ready": "Ready",
    }
    return pd.DataFrame(
        [
            {
                "Order": r["order_id"],
                "Product": r["product"],
                "Plant": r["plant"],
                "Planned start": r["planned_start"],
                "Pieces": r["pieces"],
                "Status": names[r["tier"]],
                "Short of": ", ".join(f"{m} by {q:g}" for m, q in r["short_of"]) or "-",
                "Below safety": ", ".join(r["below_safety"]) or "-",
            }
            for r in rows
        ]
    )
