"""
radar/cost_bridge.py - why did the cost of one unit change between two months?

THE IDEA (the same as your margin bridge on the Data overview page)
    Cost of one good unit = material cost + conversion cost (labour + machine),
    divided by the good units made. We split the CHANGE between two months into
    pieces that add up EXACTLY to it:

        PRICE effect       a material got more (or less) expensive
        SCRAP (material)   more material was used per good unit
        SCRAP (conversion) labour and machine time was wasted on scrapped units
        EFFICIENCY effect  labour and machine cost per STARTED unit changed

THE MATHS (a standard two-step split, so the pieces add up exactly)
    For every raw material m:
        P = average price paid per unit      q = quantity used per GOOD unit
    Material cost per good unit = sum over m of ( P x q )
    Change = sum( (P1 - P0) x q1 )      <- price effect of each material
           + sum( P0 x (q1 - q0) )      <- scrap: extra material (the bill of materials is fixed)
    Conversion per good unit = k / y, with k = conversion cost per STARTED unit and
    y = yield (good units / started units). Then
           c1 - c0 = (k1 - k0) / y1     <- efficiency effect
                   + k0 x (1/y1 - 1/y0) <- scrap: wasted labour and machine time
    Everything adds up exactly. (Scrap shows twice: it wastes material AND time.)

NOTE ON TIMING: material is used oldest batch first (FIFO), so a price rise reaches
the cost of finished units only after the older, cheaper batches are used up.
Compare months that are far enough apart.

WHY THIS IS CODE AND NOT THE AI (Sprint 3, Part 1 and the course habit of your
app: "the model decides WHAT to compare; tested code does the arithmetic").
The agent calls this as a tool and explains the result. It never calculates.
"""

import pandas as pd  # tables


def _month_table(t: dict, product: str, month: str) -> dict | None:
    """Collect the numbers of ONE product in ONE month (month looks like '2026-06')."""
    prod = t["production_orders"]  # prepared production orders
    start = pd.Timestamp(month + "-01")  # first day of the month
    end = start + pd.offsets.MonthBegin(1)  # first day of the next month
    orders = prod[
        (prod["material_id"] == product)
        & (prod["actual_start"] >= start)
        & (prod["actual_start"] < end)
    ]
    if len(orders) == 0:  # no production that month
        return None
    good = float(orders["qty_good"].sum())  # good units made
    started = float(orders["qty_started"].sum())  # units started (good + scrapped)
    cons = t["consumption"]  # material used
    used = cons[cons["order_id"].isin(orders["order_id"])].copy()  # only these orders
    used["cost"] = used["qty"] * used["unit_cost"]  # cost of each slice of material
    by_material = used.groupby("material_id").agg(
        qty=("qty", "sum"), cost=("cost", "sum")
    )  # per raw material
    costs = t["production_costs"]  # conversion costs
    conv = costs[costs["order_id"].isin(orders["order_id"])]
    conversion = float((conv["labour_cost"] + conv["machine_cost"]).sum())  # labour + machine
    return {
        "good_units": good,
        "yield": good / started,  # y: good units / started units
        "conversion_per_started": conversion / started,  # k: conversion cost per STARTED unit
        "price": (by_material["cost"] / by_material["qty"]).to_dict(),  # P: average price per unit
        "qty_per_good": (by_material["qty"] / good).to_dict(),  # q: quantity per good unit
        "conversion_per_good": conversion / good,  # conversion cost per good unit
        "material_per_good": float(by_material["cost"].sum() / good),  # material cost per good unit
    }


def cost_bridge(t: dict, product: str, from_month: str, to_month: str) -> dict:
    """Split the change in cost per good unit between two months into its causes.

    t: prepared tables (see radar.detectors.prepare)
    Returns a dictionary with the two costs, the change, and the list of effects.
    """
    a = _month_table(t, product, from_month)  # the earlier month
    b = _month_table(t, product, to_month)  # the later month
    if a is None or b is None:  # we cannot compare with an empty month
        return {"error": f"No production of {product} in {from_month} or {to_month}."}
    effects = []  # the pieces of the bridge
    quantity_effect = 0.0  # all quantity changes are added into ONE piece
    for material in sorted(set(a["price"]) & set(b["price"])):  # materials used in both months
        price_effect = (b["price"][material] - a["price"][material]) * b["qty_per_good"][
            material
        ]  # (P1-P0) x q1
        quantity_effect += a["price"][material] * (
            b["qty_per_good"][material] - a["qty_per_good"][material]
        )  # P0 x (q1-q0)
        effects.append(
            {
                "driver": f"Price of {material}",
                "kind": "price",
                "material_id": material,
                "effect_per_unit": round(price_effect, 4),
            }
        )
    effects.append(
        {
            "driver": "Scrap: extra material per good unit",
            "kind": "scrap_material",
            "material_id": None,
            "effect_per_unit": round(quantity_effect, 4),
        }
    )
    efficiency = (b["conversion_per_started"] - a["conversion_per_started"]) / b[
        "yield"
    ]  # (k1 - k0) / y1
    scrap_time = a["conversion_per_started"] * (
        1 / b["yield"] - 1 / a["yield"]
    )  # k0 x (1/y1 - 1/y0)
    effects.append(
        {
            "driver": "Scrap: wasted labour and machine time",
            "kind": "scrap_conversion",
            "material_id": None,
            "effect_per_unit": round(scrap_time, 4),
        }
    )
    effects.append(
        {
            "driver": "Labour and machine efficiency",
            "kind": "efficiency",
            "material_id": None,
            "effect_per_unit": round(efficiency, 4),
        }
    )
    cost_from = a["material_per_good"] + a["conversion_per_good"]  # total cost per unit, earlier
    cost_to = b["material_per_good"] + b["conversion_per_good"]  # total cost per unit, later
    effects.sort(key=lambda e: abs(e["effect_per_unit"]), reverse=True)  # the biggest driver first
    total_effects = sum(e["effect_per_unit"] for e in effects)  # what the pieces add up to
    return {
        "product": product,
        "from_month": from_month,
        "to_month": to_month,
        "cost_per_good_unit_from": round(cost_from, 4),
        "cost_per_good_unit_to": round(cost_to, 4),
        "change": round(cost_to - cost_from, 4),
        "sum_of_effects": round(total_effects, 4),  # must equal "change" (rounding aside)
        "effects": effects,
    }


def bridge_as_text(result: dict, top: int = 5) -> str:
    """A short text version for the agent to read (and for a human to read too)."""
    if "error" in result:  # pass errors on as plain text
        return "ERROR: " + result["error"]
    lines = [
        f"Cost per good unit of {result['product']}: {result['cost_per_good_unit_from']:.3f} in "
        f"{result['from_month']} -> {result['cost_per_good_unit_to']:.3f} in {result['to_month']} "
        f"(change {result['change']:+.3f}).",
        "Biggest drivers (euro per good unit):",
    ]
    for e in result["effects"][:top]:  # only the top few
        lines.append(f"  {e['effect_per_unit']:+.4f}  {e['driver']}")
    lines.append(f"The effects add up to {result['sum_of_effects']:+.3f}.")
    return "\n".join(lines)
