# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
radar/impact.py - the impact chain: who depends on a vendor? (plain code; the numbers come from code)

THE CHAIN
    vendor  ->  the materials it supplies (info records)
            ->  the products that use them, through EVERY level of the bill of materials (a material used on two paths is added up)
            ->  the customer orders of those products that are still OPEN on the as-of day
            ->  the customers behind them
    and, with the run-out projection (radar/runout.py): when the vendor's materials at the plant that makes the product are projected to fall below
    their safety stock, and how many of the open orders are due on or after that date.

WHAT IT CLAIMS, AND WHAT IT DOES NOT
    It claims EXPOSURE: these orders depend on this vendor. It does NOT say they will be late. In the practice factories there is no link between
    material shortages and late customer orders (the late orders sit on two products and have another cause; tested on 2026-11-25, see docs/README_full.md
    section 12p), so a prediction of lateness could not be checked. "Due on or after the projected shortage date" is a flag for a planner to look at, not a forecast.

TWO LEVELS OF DETAIL (least privilege: each department sees only its own data)
    "customer"  Logistics and admins: products, open orders, units, customers, names, the shortage dates
    "product"   Purchasing: only which products depend on the vendor. No customers, no order counts, no stock.

Only what was known on the as-of day is used: an order shipped AFTER the as-of day is still open on that day.
"""

import pandas as pd

from radar import runout
from radar.purchasing import count_of

STATUS_ORDER = ["below safety now", "urgent", "watch", "possible", "ok"]


def _children(tables: dict) -> dict:
    """parent material -> [(child material, quantity per parent)] from the bill of materials."""
    kids: dict = {}
    for parent, child, qty in tables["bom"][
        ["parent_material_id", "child_material_id", "qty_per_parent"]
    ].itertuples(index=False):
        kids.setdefault(parent, []).append((child, float(qty)))
    return kids


def bom_closure(tables: dict, product: str, kids: dict | None = None) -> dict:
    """Every material below a product, at every level, with the units needed for ONE unit of the product (a material on two paths is added up)."""
    kids = kids if kids is not None else _children(tables)
    found: dict = {}

    def walk(node: str, factor: float, path: frozenset) -> None:
        for child, qty in kids.get(node, []):
            if child in path:  # a loop in the data must never run for ever
                continue
            found[child] = found.get(child, 0.0) + factor * qty
            walk(child, factor * qty, path | {child})

    walk(product, 1.0, frozenset({product}))
    return found


def vendor_materials(tables: dict, vendor_id: str) -> list[str]:
    """The materials a vendor supplies (its info records), sorted."""
    records = tables["info_records"]
    return sorted(records.loc[records["vendor_id"] == vendor_id, "material_id"].unique().tolist())


def open_orders(tables: dict, as_of: pd.Timestamp) -> pd.DataFrame:
    """Customer orders placed on or before the as-of day and not yet fully shipped on that day, with the quantity still open."""
    orders = tables["sales_orders"]
    orders = orders[orders["order_date"] <= as_of]
    shipped = tables["deliveries"]
    shipped = shipped[shipped["ship_date"] <= as_of].groupby("sales_order_id")["qty_shipped"].sum()
    orders = orders.assign(qty_open=orders["qty"] - orders["sales_order_id"].map(shipped).fillna(0))
    return orders[orders["qty_open"] > 0][
        ["sales_order_id", "customer_id", "material_id", "qty_open", "requested_date"]
    ].rename(columns={"material_id": "product"})


def _home_plant(tables: dict) -> dict:
    """product -> the plant that makes most of it (production orders)."""
    orders = tables["production_orders"]
    return {
        product: group["plant_id"].mode().iloc[0]
        for product, group in orders.groupby("material_id")
        if len(group)
    }


def _worst(rows: list[dict]) -> dict | None:
    return min(rows, key=lambda r: STATUS_ORDER.index(r["status"])) if rows else None


def _shortage(rows: list[dict], as_of: pd.Timestamp) -> tuple[pd.Timestamp | None, str | None]:
    """The earliest projected shortage among a product's vendor materials at its plant: (date, 'likely' or 'possible'), or (None, None)."""
    likely = []
    for r in rows:
        if r["status"] == "below safety now":
            likely.append(as_of)
        elif r["status"] in ("urgent", "watch") and r["warning_day"] is not None:
            likely.append(as_of + pd.Timedelta(days=r["warning_day"]))
    if likely:
        return min(likely), "likely"
    possible = [
        as_of + pd.Timedelta(days=r["possible_day"])
        for r in rows
        if r["status"] == "possible" and r["possible_day"] is not None
    ]
    return (min(possible), "possible") if possible else (None, None)


def impact_of_vendor(
    tables: dict,
    as_of: pd.Timestamp,
    vendor_id: str,
    with_runout: bool = True,
    stock_rows: dict | None = None,
) -> dict:
    """The whole chain for one vendor. `known` is False for a vendor that does not exist.
    `stock_rows` (optional) are the run-out rows already worked out for this day, keyed by (plant, material), so that many vendors do not repeat the work."""
    known = bool((tables["vendors"]["vendor_id"] == vendor_id).any())
    materials = vendor_materials(tables, vendor_id)
    result = {
        "vendor_id": vendor_id,
        "known": known,
        "as_of": f"{as_of:%Y-%m-%d}",
        "materials": materials,
        "products": [],
        "customers": [],
        "totals": {"products": 0, "orders": 0, "units": 0, "customers": 0},
    }
    if not known or not materials:
        return result
    kids = _children(tables)
    orders = open_orders(tables, as_of)
    home = _home_plant(tables)
    by_stock = {}
    if with_runout:
        by_stock = (
            stock_rows
            if stock_rows is not None
            else {(r["plant_id"], r["material_id"]): r for r in runout.runout_rows(tables, as_of)}
        )
    names = tables["customers"].set_index("customer_id")["customer_name"].to_dict()
    exposed_orders = []
    for product in sorted(
        orders["product"].unique().tolist() + [p for p in home if p not in set(orders["product"])]
    ):
        closure = bom_closure(tables, product, kids)
        used = sorted(m for m in materials if m in closure)
        if not used:
            continue
        mine = orders[orders["product"] == product]
        plant = home.get(product)
        rows = [by_stock[(plant, m)] for m in used if (plant, m) in by_stock]
        date, kind = _shortage(rows, as_of) if rows else (None, None)
        after = mine[mine["requested_date"] >= date] if date is not None else mine.iloc[0:0]
        worst = _worst(rows)
        result["products"].append(
            {
                "product": product,
                "plant": plant,
                "uses": used,
                "per_unit": {m: round(closure[m], 3) for m in used},
                "materials_in_product": len(closure),
                "open_orders": int(len(mine)),
                "open_units": int(mine["qty_open"].sum()),
                "customers": int(mine["customer_id"].nunique()),
                "earliest_due": None if mine.empty else f"{mine['requested_date'].min():%Y-%m-%d}",
                "weakest_stock": None
                if worst is None
                else {
                    "material": worst["material_id"],
                    "plant": worst["plant_id"],
                    "status": worst["status"],
                },
                "shortage_date": None if date is None else f"{date:%Y-%m-%d}",
                "shortage_kind": kind,
                "orders_due_after_shortage": int(len(after)),
                "units_due_after_shortage": int(after["qty_open"].sum()),
                "after_orders": [
                    {
                        "sales_order_id": r.sales_order_id,
                        "customer_id": r.customer_id,
                        "product": product,
                        "qty_open": int(r.qty_open),
                        "requested_date": f"{r.requested_date:%Y-%m-%d}",
                    }
                    for r in after.itertuples()
                ],
            }
        )
        exposed_orders.append(mine)
    result["products"].sort(key=lambda p: (-p["open_units"], p["product"]))
    if exposed_orders:
        everything = pd.concat(exposed_orders)
        grouped = (
            everything.groupby("customer_id")
            .agg(
                orders=("sales_order_id", "count"),
                units=("qty_open", "sum"),
                earliest_due=("requested_date", "min"),
            )
            .reset_index()
        )
        grouped = grouped.sort_values(["units", "customer_id"], ascending=[False, True])
        result["customers"] = [
            {
                "customer_id": r.customer_id,
                "customer_name": names.get(r.customer_id, ""),
                "orders": int(r.orders),
                "units": int(r.units),
                "earliest_due": f"{r.earliest_due:%Y-%m-%d}",
            }
            for r in grouped.itertuples()
        ]
        result["totals"] = {
            "products": len(result["products"]),
            "orders": int(len(everything)),
            "units": int(everything["qty_open"].sum()),
            "customers": int(everything["customer_id"].nunique()),
        }
    else:
        result["totals"]["products"] = len(result["products"])
    return result


# ---------------------------------------------------------------------------
# HOW IT IS SHOWN
# ---------------------------------------------------------------------------
def impact_as_text(result: dict, level: str = "customer", limit: int = 5) -> str:
    """A plain text version for the agent and for people. level 'product' (Purchasing) never contains a customer, an order count or stock."""
    vendor = result["vendor_id"]
    if not result["known"]:
        return f"ERROR: there is no vendor '{vendor}'."
    mats = ", ".join(result["materials"]) or "nothing"
    if not result["products"]:
        return f"Vendor {vendor} supplies {mats}, and no product that is sold uses it, so no customer order depends on it."
    n = len(result["products"])
    names = ", ".join(p["product"] for p in result["products"])
    shown = max(1, min(int(limit), 20))
    if level == "product":
        lines = [
            f"Vendor {vendor} supplies {mats}. It is used by {count_of(n, 'product')}: {names}."
        ]
        for p in result["products"][:shown]:
            lines.append(
                f"- {p['product']}: uses {', '.join(p['uses'])} (that is {len(p['uses'])} of its {p['materials_in_product']} materials)."
            )
        lines.append(
            "Basis: this shows which products depend on the vendor. It shows no customer or stock data."
        )
        return "\n".join(lines)
    t = result["totals"]
    lines = [
        f"Vendor {vendor} supplies {mats}. It is used by {count_of(n, 'product')} ({names}). "
        f"{count_of(t['orders'], 'open customer order')} ({count_of(t['units'], 'unit')}) from {count_of(t['customers'], 'customer')} depend on it."
    ]
    for p in result["products"][:shown]:
        line = f"- {p['product']}" + (f" (made at {p['plant']})" if p["plant"] else "")
        line += f": uses {', '.join(p['uses'])}; {count_of(p['open_orders'], 'open order')}, {count_of(p['open_units'], 'unit')}, {count_of(p['customers'], 'customer')}"
        line += (f", earliest due {p['earliest_due']}" if p["earliest_due"] else "") + "."
        w = p["weakest_stock"]
        if w and p["shortage_date"]:
            verb = "is likely to be" if p["shortage_kind"] == "likely" else "could be"
            line += f" {w['material']} at {w['plant']} {verb} below safety on {p['shortage_date']}; {p['orders_due_after_shortage']} of those orders ({count_of(p['units_due_after_shortage'], 'unit')}) are due on or after that date."
        elif w:
            line += f" {w['material']} at {w['plant']} is not expected to fall below safety within 30 days."
        lines.append(line)
    top = result["customers"][:shown]
    if top:
        lines.append(
            "Customers with the most units open: "
            + "; ".join(
                f"{c['customer_id']} {c['customer_name']} ({count_of(c['units'], 'unit')}, {count_of(c['orders'], 'order')})"
                for c in top
            )
            + "."
        )
    lines.append(
        "Basis: this shows who depends on the vendor. It does not predict late deliveries: in the practice data a shortage and a late order were not linked."
    )
    return "\n".join(lines)


def product_frame(result: dict, level: str = "customer") -> pd.DataFrame:
    """The products as a table with plain column names (the product level has no order, customer or stock columns)."""
    rows = []
    for p in result["products"]:
        row = {
            "Product": p["product"],
            "Uses": ", ".join(p["uses"]),
            "Of its materials": f"{len(p['uses'])} of {p['materials_in_product']}",
        }
        if level == "customer":
            w = p["weakest_stock"]
            row |= {
                "Made at": p["plant"] or runout.DASH,
                "Open orders": p["open_orders"],
                "Open units": p["open_units"],
                "Customers": p["customers"],
                "Earliest due": p["earliest_due"] or runout.DASH,
                "Weakest stock": runout.DASH
                if w is None
                else f"{w['material']} at {w['plant']}: {runout.STATUS_LABELS[w['status']]}",
                "Shortage date": runout.DASH
                if p["shortage_date"] is None
                else f"{p['shortage_date']} ({p['shortage_kind']})",
                "Orders due after it": p["orders_due_after_shortage"]
                if p["shortage_date"]
                else runout.DASH,
            }
        rows.append(row)
    return pd.DataFrame(rows)


def customer_frame(result: dict, limit: int = 15) -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "Customer": c["customer_id"],
                "Name": c["customer_name"],
                "Open orders": c["orders"],
                "Open units": c["units"],
                "Earliest due": c["earliest_due"],
            }
            for c in result["customers"][:limit]
        ]
    )
