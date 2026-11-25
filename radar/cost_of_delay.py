# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
radar/cost_of_delay.py - what could a delay cost? (plain code; the numbers come from code)

THE VALUE. The open customer orders that depend on a vendor (radar/impact.py) are valued AT COST: units x the standard cost of one good unit of the product. Customer orders have
NO PRICE in the data, so this is never a selling price and never a revenue. The standard unit cost of a product is the mean of (material + labour + machine cost) / good units over
its last 20 finished production orders on or before the as-of day (a later order is not seen).

THE COST OF WAITING. Two rates the USER gives (the app knows no penalty and no carrying rate, and does not invent them; both default to 0):
    penalty   value x penalty % per day / 100 x days of delay
    carrying  value x carrying % per year / 100 x days of delay / 365
If every exposed order were delayed by that many days: an upper bound for a what-if, not a forecast. Nothing here says that any order will be delayed.

SCOPE. "all": every open order that depends on the vendor. "after_shortage": only the orders due on or after the projected shortage date (radar/impact.py), a smaller set.
"""

import pandas as pd

from radar import impact
from radar.purchasing import count_of

ORDERS_BACK = 20
SCOPES = ("all", "after_shortage")


def standard_unit_costs(tables: dict, as_of: pd.Timestamp) -> dict:
    """product -> cost of one good unit (mean over the last 20 finished orders on or before the as-of day). A product with no finished order is absent."""
    orders = tables["production_orders"]
    done = orders[
        orders["actual_finish"].notna()
        & (orders["actual_finish"] <= as_of)
        & (orders["qty_good"] > 0)
    ]
    done = done.merge(tables["production_costs"], on="order_id")
    done = done.assign(
        unit_cost=(done["material_cost"] + done["labour_cost"] + done["machine_cost"])
        / done["qty_good"]
    )
    done = done.sort_values(["actual_finish", "order_id"], ascending=False)
    return {
        product: round(float(group.head(ORDERS_BACK)["unit_cost"].mean()), 4)
        for product, group in done.groupby("material_id")
    }


def estimate(
    tables: dict,
    as_of: pd.Timestamp,
    vendor_id: str,
    delay_days: int = 7,
    penalty_pct_per_day: float = 0.0,
    carrying_pct_per_year: float = 0.0,
    scope: str = "all",
) -> dict:
    """The value at cost of the exposed open orders and the cost of waiting for the given rates. `known` is False for a vendor that does not exist."""
    chain = impact.impact_of_vendor(tables, as_of, vendor_id, with_runout=scope == "after_shortage")
    costs = standard_unit_costs(tables, as_of)
    rows, missing = [], []
    for product in chain["products"]:
        units = (
            product["units_due_after_shortage"]
            if scope == "after_shortage"
            else product["open_units"]
        )
        if units == 0:
            continue
        if product["product"] not in costs:
            missing.append(product["product"])
            continue
        rows.append(
            {
                "product": product["product"],
                "units": int(units),
                "unit_cost": costs[product["product"]],
                "value": round(units * costs[product["product"]], 2),
            }
        )
    value = round(sum(r["value"] for r in rows), 2)
    penalty = round(value * penalty_pct_per_day / 100 * delay_days, 2)
    carrying = round(value * carrying_pct_per_year / 100 * delay_days / 365, 2)
    return {
        "vendor_id": vendor_id,
        "known": chain["known"],
        "as_of": f"{as_of:%Y-%m-%d}",
        "scope": scope,
        "delay_days": delay_days,
        "penalty_pct_per_day": penalty_pct_per_day,
        "carrying_pct_per_year": carrying_pct_per_year,
        "products": rows,
        "no_cost_data": missing,
        "totals": {
            "units": int(sum(r["units"] for r in rows)),
            "value": value,
            "penalty": penalty,
            "carrying": carrying,
            "cost": round(penalty + carrying, 2),
        },
    }


def estimate_as_text(result: dict) -> str:
    """The estimate as plain text for the agent and for people."""
    vendor = result["vendor_id"]
    if not result["known"]:
        return f"ERROR: there is no vendor '{vendor}'."
    t = result["totals"]
    what = (
        "open customer orders that depend on it"
        if result["scope"] == "all"
        else "open customer orders that depend on it and are due on or after a projected shortage"
    )
    if not result["products"]:
        return f"Vendor {vendor}: no {what} on {result['as_of']}, so there is nothing to value."
    parts = ", ".join(
        f"{p['product']} {count_of(p['units'], 'unit')} at {p['unit_cost']:.2f}"
        for p in result["products"][:6]
    )
    lines = [
        f"Vendor {vendor} on {result['as_of']}: the {what} are worth {t['value']:,.2f} AT COST ({count_of(t['units'], 'unit')}: {parts})."
    ]
    if result["penalty_pct_per_day"] or result["carrying_pct_per_year"]:
        lines.append(
            f"If every one of them were delayed by {count_of(result['delay_days'], 'day')}: a penalty of {result['penalty_pct_per_day']:g}% of the value per day would cost {t['penalty']:,.2f}, "
            f"and carrying cost at {result['carrying_pct_per_year']:g}% a year {t['carrying']:,.2f}, together {t['cost']:,.2f}."
        )
    else:
        lines.append(
            "No penalty or carrying rate was given, so no cost of waiting is calculated. Give the rates you use and it will."
        )
    if result["no_cost_data"]:
        lines.append(f"No cost data for {', '.join(result['no_cost_data'])}: they are not valued.")
    lines.append(
        "Basis: AT COST (production cost per good unit, last 20 finished orders), because customer orders have no price in the data. An upper bound if every exposed order were delayed, "
        "not a forecast: nothing says an order will be delayed. The rates are yours: the app knows no penalty or carrying rate."
    )
    return "\n".join(lines)


def estimate_frame(result: dict) -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "Product": p["product"],
                "Open units": p["units"],
                "Cost per unit": p["unit_cost"],
                "Value at cost": p["value"],
            }
            for p in result["products"]
        ]
    )
