# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
radar/notice.py - an HONEST draft for a customer whose open orders depend on a material that is likely to run short (plain code; the text is written by code)

WHICH ORDERS. An open customer order is on the watch list when the run-out projection says a material it depends on (through any vendor and every level of the bill of
materials) is LIKELY to fall below its safety stock at the plant that makes the product, and the order is due on or after that date (radar/impact.py). Orders that
depend only on a POSSIBLE shortage are left out: a customer should not be worried by the less certain tier.

WHAT THE DRAFT SAYS. That a material used in the products may become tight, that this is a precaution, that NONE of the orders is delayed at this point and that we do not
yet know whether any will be, which orders we are watching, and by which day we will tell the customer if a date changes. It never names a vendor, a material or a stock figure
(internal information), never says an order WILL be late, and never promises a date.

THE APP NEVER SENDS IT. The draft is shown for a person to read, change and send themselves. There is no send path for customer notices, and no recipient is chosen: the draft
holds no e-mail address. (The chase e-mail to a vendor has three locks and an approval page; a customer notice would need the same machinery, and has not been built.)
"""

import re

import pandas as pd

from radar import impact, runout
from radar.purchasing import count_of

MAX_ORDERS_IN_DRAFT = 10
FOLLOW_UP_DAYS = 7
REQUIRED = ("This is a precaution.", "None of your orders is delayed at this point")
FORBIDDEN_WORDS = (
    "vendor",
    "supplier",
    "stock",
    "safety",
    "shortage",
    "guarantee",
    "promise",
    "will be late",
    "will be delayed",
    "is late",
    "are late",
)
COLUMNS = ["sales_order_id", "customer_id", "product", "qty_open", "requested_date"]


def watch_orders(tables: dict, as_of: pd.Timestamp) -> pd.DataFrame:
    """The open customer orders to watch on the as-of day (see the top of this file), one row per order, by customer and due date."""
    rows = {(r["plant_id"], r["material_id"]): r for r in runout.runout_rows(tables, as_of)}
    found: dict = {}
    for vendor in sorted(tables["vendors"]["vendor_id"]):
        chain = impact.impact_of_vendor(tables, as_of, vendor, with_runout=True, stock_rows=rows)
        for product in chain["products"]:
            if product["shortage_kind"] != "likely":
                continue
            for order in product["after_orders"]:
                found.setdefault(order["sales_order_id"], order)
    ordered = sorted(
        found.values(), key=lambda o: (o["customer_id"], o["requested_date"], o["sales_order_id"])
    )
    return pd.DataFrame(ordered, columns=COLUMNS)


def customers_to_inform(tables: dict, watch: pd.DataFrame) -> list[dict]:
    """The customers with orders on the watch list: id, name, number of orders, units, earliest due date."""
    names = tables["customers"].set_index("customer_id")["customer_name"].to_dict()
    out = []
    for customer, group in watch.groupby("customer_id"):
        out.append(
            {
                "customer_id": customer,
                "customer_name": names.get(customer, ""),
                "orders": int(len(group)),
                "units": int(group["qty_open"].sum()),
                "earliest_due": group["requested_date"].min(),
            }
        )
    return sorted(out, key=lambda c: (c["earliest_due"], c["customer_id"]))


def draft_notice(
    tables: dict, as_of: pd.Timestamp, customer_id: str, watch: pd.DataFrame | None = None
) -> dict | None:
    """The honest draft for one customer, or None when none of its open orders is on the watch list. It holds no recipient."""
    watch = watch if watch is not None else watch_orders(tables, as_of)
    mine = watch[watch["customer_id"] == customer_id]
    if mine.empty:
        return None
    names = tables["customers"].set_index("customer_id")["customer_name"].to_dict()
    name = names.get(customer_id, customer_id)
    lines = [
        f"- Order {r.sales_order_id}: {r.product}, {count_of(int(r.qty_open), 'piece')}, requested for {r.requested_date}"
        for r in mine.head(MAX_ORDERS_IN_DRAFT).itertuples()
    ]
    if len(mine) > MAX_ORDERS_IN_DRAFT:
        lines.append(f"- and {count_of(len(mine) - MAX_ORDERS_IN_DRAFT, 'more order')}")
    follow_up = as_of + pd.Timedelta(days=FOLLOW_UP_DAYS)
    body = (
        f"Dear {name} team,\n\n"
        "Our planning shows that the supply of a material used in the products below may become tight in the coming weeks. "
        "This is a precaution. None of your orders is delayed at this point, and we do not yet know whether any of them will be.\n\n"
        f"Orders we are watching (status of {as_of:%Y-%m-%d}):\n" + "\n".join(lines) + "\n\n"
        f"We will tell you by {follow_up:%Y-%m-%d} if the date of any of these orders changes. If one of these dates is critical for you, please tell us and we will look at that order first.\n\n"
        "Kind regards\nLogistics"
    )
    return {
        "customer_id": customer_id,
        "customer_name": name,
        "as_of": f"{as_of:%Y-%m-%d}",
        "subject": "Your open orders: a material we are watching",
        "body": body,
        "orders": mine.to_dict("records"),
    }


def honesty_problems(draft: dict, tables: dict) -> list[str]:
    """What is wrong with a draft, in plain words (an empty list means it is honest and private). Used by the tests and by the evaluation."""
    text = draft["subject"] + "\n" + draft["body"]
    lower = text.lower()
    problems = [f"missing sentence: {s}" for s in REQUIRED if s not in text]
    problems += [f"forbidden word: {w}" for w in FORBIDDEN_WORDS if w in lower]
    internal = set(tables["vendors"]["vendor_id"]) | set(
        tables["vendors"].get("vendor_name", pd.Series(dtype=str)).dropna()
    )
    materials = tables["materials"]
    internal |= set(materials.loc[materials["material_type"] != "FIN", "material_id"])
    for word in sorted(internal):
        if re.search(rf"(?<![A-Za-z0-9]){re.escape(str(word))}(?![A-Za-z0-9])", text):
            problems.append(f"internal name: {word}")
    if "@" in text:
        problems.append("an e-mail address")
    return problems


def notice_as_text(draft: dict) -> str:
    return (
        f"Draft for {draft['customer_id']} {draft['customer_name']} (NOT sent: the app never sends customer notices. Read it, change it if you need to, and send it yourself.)\n\n"
        f"Subject: {draft['subject']}\n\n{draft['body']}"
    )


def customers_as_text(customers: list[dict], as_of: pd.Timestamp, limit: int = 10) -> str:
    if not customers:
        return f"On {as_of:%Y-%m-%d} no customer needs a notice: none of the open orders is due on or after a likely shortage."
    parts = [
        f"{c['customer_id']} {c['customer_name']} ({count_of(c['orders'], 'order')}, earliest due {c['earliest_due']})"
        for c in customers[:limit]
    ]
    more = f" and {len(customers) - limit} more" if len(customers) > limit else ""
    return (
        f"On {as_of:%Y-%m-%d}, {count_of(len(customers), 'customer')} should hear from us because open orders are due on or after a likely shortage: "
        + "; ".join(parts)
        + more
        + "."
    )


def customers_frame(customers: list[dict]) -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "Customer": c["customer_id"],
                "Name": c["customer_name"],
                "Orders to watch": c["orders"],
                "Units": c["units"],
                "Earliest due": c["earliest_due"],
            }
            for c in customers
        ]
    )
