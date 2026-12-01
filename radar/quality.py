# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
radar/quality.py - the quality view: which BATCH is bad, from which vendor, and which products did it hit? (plain code)

THE RULE. Group the finished production orders of the last WINDOW_DAYS days by their key batch (the purchased batch of the key material; the start-up batch 'INIT' has
no vendor and is left out). A batch is SUSPECT when at least MIN_ORDERS orders used it and their scrap rate (pieces scrapped / pieces started) is at least MIN_SCRAP.
The vendor and material come from the purchase order of the batch; the inspection lot of the batch, if there is one, is shown as extra evidence.

WHY BATCHES AND NOT POOLED INSPECTION LOTS (found by measuring, 2026-11-25). In the practice factories a bad batch is ONE inspection lot (4 defects in 50 pieces) inspected
weeks before production used it, so a defect rate pooled over the lots of a vendor-material hides it. The production orders that used the batch show it clearly: 6% to 9%
scrap against a 99th percentile of 3.3% for normal orders. The first version of this view (pooled lots) found 9.5% of the real problems at best and was replaced.

THE SETTINGS were chosen on the tuning factories only (evaluation/run_quality_eval.py --sweep); the confirmation factories were judged once.
Only what was known on the as-of day is used (an order not yet finished, a purchase order not yet placed or a lot not yet inspected is not seen).

WHAT IT IS AND IS NOT. It shows which batch the scrap points to, with the vendor link. It does not prove the vendor caused it: other things can raise scrap on the same orders.
"""

import pandas as pd

WINDOW_DAYS = 30
MIN_ORDERS = 3
MIN_SCRAP = 0.05


def suspects(
    tables: dict,
    as_of: pd.Timestamp,
    window_days: int = WINDOW_DAYS,
    min_orders: int = MIN_ORDERS,
    min_scrap: float = MIN_SCRAP,
) -> list[dict]:
    """The suspect batches on the as-of day, the highest scrap first."""
    orders = tables["production_orders"]
    done = orders[orders["actual_finish"].notna() & (orders["actual_finish"] <= as_of)]
    start = as_of - pd.Timedelta(days=window_days)
    recent = done[
        (done["actual_finish"] > start)
        & done["key_batch_id"].notna()
        & (done["key_batch_id"] != "INIT")
    ]
    placed = tables["purchase_orders"]
    placed = placed[placed["order_date"] <= as_of]
    lots = tables["inspection_lots"]
    lots = lots[lots["inspection_date"] <= as_of]
    rows = []
    for batch, group in recent.groupby("key_batch_id"):
        started, scrapped = int(group["qty_started"].sum()), int(group["qty_scrap"].sum())
        if len(group) < min_orders or started == 0 or scrapped / started < min_scrap:
            continue
        origin = placed[placed["batch_id"] == batch]
        lot = lots[lots["batch_id"] == batch]
        products = sorted(group["material_id"].unique().tolist())
        usual = done[
            (done["actual_finish"] <= start)
            & (done["actual_finish"] > start - pd.Timedelta(days=180))
            & done["material_id"].isin(products)
        ]
        usual_rate = (
            None
            if usual.empty
            else round(float(usual["qty_scrap"].sum() / usual["qty_started"].sum()), 4)
        )
        rows.append(
            {
                "batch_id": batch,
                "vendor_id": None if origin.empty else origin["vendor_id"].iloc[0],
                "material_id": None if origin.empty else origin["material_id"].iloc[0],
                "orders": int(len(group)),
                "started": started,
                "scrapped": scrapped,
                "scrap": round(scrapped / started, 4),
                "usual_scrap": usual_rate,
                "products": sorted(
                    {
                        (p, plant)
                        for p, plant in zip(group["material_id"], group["plant_id"], strict=True)
                    }
                ),
                "first_finish": f"{group['actual_finish'].min():%Y-%m-%d}",
                "last_finish": f"{group['actual_finish'].max():%Y-%m-%d}",
                "lot": None
                if lot.empty
                else {
                    "defects": int(lot["defects_found"].sum()),
                    "sample": int(lot["sample_size"].sum()),
                },
            }
        )
    rows.sort(key=lambda r: (-r["scrap"], r["batch_id"]))
    return rows


def orders_checked(tables: dict, as_of: pd.Timestamp, window_days: int = WINDOW_DAYS) -> int:
    orders = tables["production_orders"]
    done = (
        orders["actual_finish"].notna()
        & (orders["actual_finish"] <= as_of)
        & (orders["actual_finish"] > as_of - pd.Timedelta(days=window_days))
    )
    return int(done.sum())


def quality_as_text(
    rows: list[dict],
    as_of: pd.Timestamp,
    checked: int,
    window_days: int = WINDOW_DAYS,
    min_scrap: float = MIN_SCRAP,
    limit: int = 5,
) -> str:
    """The quality view as plain text for the agent and for people."""
    if not rows:
        return f"On {as_of:%Y-%m-%d} no batch shows a scrap rate of {min_scrap:.0%} or more in the production orders of the last {window_days} days ({checked} orders checked)."
    plural = "es" if len(rows) != 1 else ""
    verb = "show" if len(rows) != 1 else "shows"
    lines = [
        f"On {as_of:%Y-%m-%d}, {len(rows)} batch{plural} {verb} a scrap rate of {min_scrap:.0%} or more in the production orders of the last {window_days} days ({checked} orders checked):"
    ]
    for row in rows[: max(1, min(int(limit), 20))]:
        who = (
            "vendor not found"
            if row["vendor_id"] is None
            else f"{row['vendor_id']} / {row['material_id']}"
        )
        usual = "" if row["usual_scrap"] is None else f", usually {row['usual_scrap']:.1%}"
        line = f"- Batch {row['batch_id']} ({who}): {row['orders']} orders, {row['scrapped']} of {row['started']} pieces scrapped ({row['scrap']:.1%}{usual}), finished {row['first_finish']} to {row['last_finish']}."
        line += (
            " Products: "
            + ", ".join(f"{product} at {plant}" for product, plant in row["products"])
            + "."
        )
        if row["lot"]:
            line += f" Its inspection lot found {row['lot']['defects']} defects in {row['lot']['sample']} pieces ({row['lot']['defects'] / row['lot']['sample']:.1%})."
        else:
            line += " It has no inspection lot on file."
        lines.append(line)
    lines.append(
        "Basis: this shows which batch the scrap points to, with the vendor link from the purchase order. It does not prove the vendor caused it."
    )
    return "\n".join(lines)


def quality_frame(rows: list[dict]) -> pd.DataFrame:
    """The suspect batches as a table with plain column names."""
    return pd.DataFrame(
        [
            {
                "Batch": r["batch_id"],
                "Vendor": r["vendor_id"] or "-",
                "Material": r["material_id"] or "-",
                "Orders": r["orders"],
                "Pieces started": r["started"],
                "Pieces scrapped": r["scrapped"],
                "Scrap rate": f"{r['scrap']:.1%}",
                "Usual scrap": "-" if r["usual_scrap"] is None else f"{r['usual_scrap']:.1%}",
                "Products": ", ".join(f"{p} at {plant}" for p, plant in r["products"]),
                "Inspection lot": "none"
                if not r["lot"]
                else f"{r['lot']['defects']} of {r['lot']['sample']}",
            }
            for r in rows
        ]
    )
