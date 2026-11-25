# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
radar/vendor_risk.py - which vendors need attention first? (plain code; the numbers come from code)

FIVE SIGNALS per vendor, each oriented so that HIGHER IS WORSE:
    lateness         mean days late against the promised date, receipts of the last 90 days
    lead_time_shift  mean lead time of the last 90 days minus that of the 90 days before (days)
    defect_rate      defects found at inspection / pieces sampled, lots of the last 180 days
    price_jump       how much higher the price of the latest order (last 90 days) is than the usual earlier price (orders 90 to 270 days before)
    overdue_orders   open orders already past their promised date

THE SCORE. For every signal the vendors are ranked against each other (a percentile, 0 = best of the vendors, 1 = worst); the score is the average of the five,
with EQUAL weights chosen before the ranking was measured (evaluation/simulation_targets.py, RISK_RANKING). A signal that is the same for every vendor
(no defects anywhere, for example) pushes nobody up.

WHAT IT IS AND IS NOT. It orders vendors by how many warning signs they show NOW compared with the other vendors. It does not say whose fault anything is:
a wrong planned lead time in our own master data makes a vendor look late (the scorecard has the same fairness check). Only what was known on the as-of day is used.
"""

import pandas as pd

SIGNALS = {
    "lateness": "late against the promise",
    "lead_time_shift": "lead time change",
    "defect_rate": "defect rate at inspection",
    "price_jump": "price increase",
    "overdue_orders": "open orders past their date",
}


def signals(tables: dict, as_of: pd.Timestamp) -> pd.DataFrame:
    """The five raw signals for every vendor (one row per vendor)."""
    vendors = sorted(tables["vendors"]["vendor_id"])
    po = tables["purchase_orders"]
    day90, day180, day270 = (as_of - pd.Timedelta(days=d) for d in (90, 180, 270))
    received = po[po["goods_receipt_date"].notna() & (po["goods_receipt_date"] <= as_of)].copy()
    received["late_days"] = (received["goods_receipt_date"] - received["promised_date"]).dt.days
    last90 = received[received["goods_receipt_date"] > day90]
    before90 = received[
        (received["goods_receipt_date"] <= day90) & (received["goods_receipt_date"] > day180)
    ]
    lateness = last90.groupby("vendor_id")["late_days"].mean()
    shift = (
        last90.groupby("vendor_id")["lead_time_days"].mean()
        - before90.groupby("vendor_id")["lead_time_days"].mean()
    )
    lots = tables["inspection_lots"]
    lots = lots[(lots["inspection_date"] <= as_of) & (lots["inspection_date"] > day180)]
    defects = (
        lots.groupby("vendor_id")["defects_found"].sum()
        / lots.groupby("vendor_id")["sample_size"].sum()
    )
    placed = po[po["order_date"] <= as_of]
    jumps: dict = {}
    for (vendor, _material), group in placed.groupby(["vendor_id", "material_id"]):
        recent = group[group["order_date"] > day90].sort_values("order_date")
        usual = group[(group["order_date"] <= day90) & (group["order_date"] > day270)]
        if len(recent) and len(usual) and usual["unit_price"].median() > 0:
            jumps[vendor] = max(
                jumps.get(vendor, 0.0),
                recent["unit_price"].iloc[-1] / usual["unit_price"].median() - 1,
            )
    overdue_mask = placed["goods_receipt_date"].isna() | (placed["goods_receipt_date"] > as_of)
    overdue = placed[overdue_mask & (placed["promised_date"] < as_of)].groupby("vendor_id").size()
    frame = pd.DataFrame(
        {
            "lateness": lateness,
            "lead_time_shift": shift,
            "defect_rate": defects,
            "price_jump": pd.Series(jumps, dtype=float),
            "overdue_orders": overdue,
        }
    ).reindex(vendors)
    return frame.fillna(0.0)


def rank_vendors(tables: dict, as_of: pd.Timestamp) -> list[dict]:
    """Every vendor with its score (0 to 1, higher = look first), the raw signals and the two signals that stand out most. Worst first."""
    raw = signals(tables, as_of)
    pct = raw.rank(pct=True, method="average")
    score = pct.mean(axis=1)
    rows = []
    for vendor in raw.index:
        order = sorted(SIGNALS, key=lambda s: (-pct.loc[vendor, s], list(SIGNALS).index(s)))
        standing = [s for s in order if pct.loc[vendor, s] >= 0.8 and raw.loc[vendor, s] > 0][:2]
        rows.append(
            {
                "vendor_id": vendor,
                "score": round(float(score[vendor]), 3),
                "signals": {s: round(float(raw.loc[vendor, s]), 3) for s in SIGNALS},
                "stands_out": standing,
            }
        )
    rows.sort(key=lambda r: (-r["score"], r["vendor_id"]))
    return rows


def _describe(signal: str, value: float) -> str:
    return {
        "lateness": f"{value:+.1f} days against the promise",
        "lead_time_shift": f"lead time {value:+.1f} days against the 90 days before",
        "defect_rate": f"{value:.1%} defects at inspection",
        "price_jump": f"the latest price is {value:.0%} above the usual",
        "overdue_orders": f"{int(value)} open order{'s' if int(value) != 1 else ''} past the promised date",
    }[signal]


def ranking_as_text(rows: list[dict], as_of: pd.Timestamp, limit: int = 5) -> str:
    """The ranking as plain text for the agent and for people."""
    shown = max(1, min(int(limit), len(rows)))
    lines = [
        f"Vendors to look at first on {as_of:%Y-%m-%d} (score 0 to 1 from five signals compared with the other vendors; higher means more warning signs):"
    ]
    for place, row in enumerate(rows[:shown], start=1):
        why = (
            "; ".join(_describe(s, row["signals"][s]) for s in row["stands_out"])
            or "no single signal stands out"
        )
        lines.append(f"{place}. {row['vendor_id']} (score {row['score']:.2f}): {why}.")
    lines.append(
        "Basis: this orders vendors by their warning signs now. It does not say whose fault anything is: a wrong planned lead time in our own data also makes a vendor look late. Check that before blaming the vendor."
    )
    return "\n".join(lines)


def ranking_frame(rows: list[dict]) -> pd.DataFrame:
    """The ranking as a table with plain column names."""
    return pd.DataFrame(
        [
            {
                "Rank": place,
                "Vendor": r["vendor_id"],
                "Score": r["score"],
                "Late vs promise (days)": r["signals"]["lateness"],
                "Lead time change (days)": r["signals"]["lead_time_shift"],
                "Defect rate": f"{r['signals']['defect_rate']:.1%}",
                "Price increase": f"{r['signals']['price_jump']:.0%}",
                "Open orders past date": int(r["signals"]["overdue_orders"]),
            }
            for place, r in enumerate(rows, start=1)
        ]
    )
