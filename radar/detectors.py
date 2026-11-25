# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
radar/detectors.py - five risk rules, written in plain code (no AI).

WHY CODE AND NOT AN AGENT? (Sprint 3, Part 1: pipeline vs agent)
    Course rule: "If the next step is always predetermined by the developer, it
    is a pipeline." Checking a lead time against a threshold has NO decision in
    it: the steps are always the same. So it belongs in plain code, which is
    free, fast, identical every time, and easy to test. The AI is used later,
    to EXPLAIN a risk, where the next step really does depend on what it finds.

THE FIVE RULES
    LEADTIME_DRIFT            a vendor's lead time rose              -> Purchasing
    SCRAP_SPIKE               a product's scrap rate jumped          -> Production
    STOCK_COVER_BREACH        stock is far below safety stock        -> Logistics
    PRICE_JUMP                a vendor's price rose                  -> Purchasing
    MASTER_DATA_LEADTIME_GAP  a planned lead time is far too short   -> Purchasing

NO PEEKING INTO THE FUTURE
    Every rule takes an "as_of" date and only uses rows that were KNOWN on that
    day (for example a goods receipt counts from its POSTING date). Without this
    the backtest would cheat.

HOW A RULE LOOKS
    detect_xxx(tables, as_of) -> a list of alerts (dictionaries)
"""

import math  # square root for the standard error

import pandas as pd  # tables

from radar.config import THRESHOLDS  # all the numbers

# Which department owns which kind of alert.
DEPARTMENT_OF = {
    "LEADTIME_DRIFT": "Purchasing",
    "PRICE_JUMP": "Purchasing",
    "MASTER_DATA_LEADTIME_GAP": "Purchasing",
    "SCRAP_SPIKE": "Production",
    "STOCK_COVER_BREACH": "Logistics",
    "CARRIER_DELAY": "Logistics",  # the three logistics rules live in radar/logistics_alerts.py, with their own registry and evaluation
    "FREIGHT_COST_JUMP": "Logistics",
    "BACKLOG_AGE": "Logistics",
    "BREAKDOWN_SPIKE": "Production",  # the three plant rules (demonstration data) live in radar/plant_alerts.py
    "INSPECTION_OVERDUE": "Production",
    "NEAR_MISS_SPIKE": "Production",
}


def prepare(tables: dict) -> dict:
    """Fix column types, remove duplicate rows and add helper columns.

    Real data is messy. This is where we clean what the generator made messy.
    """
    t = dict(tables)  # a shallow copy: we replace tables, we do not edit the original

    po = (
        t["purchase_orders"].drop_duplicates(subset=["po_id", "po_item"]).copy()
    )  # remove duplicate rows
    for col in ["order_date", "promised_date", "goods_receipt_date", "gr_posting_date"]:
        po[col] = pd.to_datetime(po[col])  # text/date -> real timestamps
    po["lead_time_days"] = (po["goods_receipt_date"] - po["order_date"]).dt.days  # real lead time
    po["planned_lead_days"] = (po["promised_date"] - po["order_date"]).dt.days  # promised lead time
    t["purchase_orders"] = po

    prod = t["production_orders"].copy()  # production orders
    for col in ["planned_start", "planned_finish", "actual_start", "actual_finish"]:
        prod[col] = pd.to_datetime(prod[col])
    prod["scrap_rate"] = prod["qty_scrap"] / prod["qty_started"]  # share scrapped
    t["production_orders"] = prod

    snap = t["stock_snapshot"].copy()  # daily stock
    snap["snapshot_date"] = pd.to_datetime(snap["snapshot_date"])
    t["stock_snapshot"] = snap

    cons = t["consumption"].copy()  # material used by production
    cons["posting_date"] = pd.to_datetime(cons["posting_date"])
    t["consumption"] = cons

    changes = t["material_changes"].copy()  # master data change log
    if len(changes):  # the table can be empty
        changes["change_date"] = pd.to_datetime(changes["change_date"])
    t["material_changes"] = changes

    lots = t["inspection_lots"].copy()  # quality inspections
    lots["inspection_date"] = pd.to_datetime(lots["inspection_date"])
    t["inspection_lots"] = lots
    return t


def _plain(value):
    """Turn numpy numbers (also inside dictionaries and lists) into plain Python numbers.

    pandas hands us numpy numbers. The checkpointer that saves the agent's steps cannot store them
    ("Type is not msgpack serializable: numpy.float64"), so NOTHING numeric leaves a rule as numpy.
    """
    if type(value).__module__ == "numpy" and hasattr(value, "item"):  # a numpy number or string
        return value.item()  # .item() gives the plain Python version
    if isinstance(value, dict):  # look inside dictionaries
        return {key: _plain(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):  # and inside lists
        return [_plain(item) for item in value]
    return value  # already plain


def make_alert(alert_type, entity, severity, as_of, message, evidence) -> dict:
    """Build one alert as a dictionary (the same shape for every rule)."""
    return {
        "alert_type": alert_type,  # e.g. "PRICE_JUMP"
        "entity": entity,  # what it is about, e.g. "V07|R10"
        "department": DEPARTMENT_OF[alert_type],  # who owns it
        "severity": severity,  # "warn" or "urgent"
        "as_of": as_of.date().isoformat(),  # the day it was found
        "message": message,  # one plain sentence
        "evidence": _plain(evidence),  # the numbers behind it, as plain Python numbers
    }


# ---------------------------------------------------------------------------
# Rule 1: LEADTIME_DRIFT
# ---------------------------------------------------------------------------
def detect_leadtime_drift(t: dict, as_of: pd.Timestamp) -> list:
    """Alert when a vendor's recent lead time is clearly longer than its usual one."""
    cfg = THRESHOLDS  # shortcut
    po = t["purchase_orders"]  # purchase orders with lead times
    known = po[
        po["gr_posting_date"].notna() & (po["gr_posting_date"] <= as_of)
    ]  # receipts booked by today
    recent_start = as_of - pd.Timedelta(
        days=cfg["leadtime_recent_days"]
    )  # start of the recent window
    base_start = as_of - pd.Timedelta(
        days=cfg["leadtime_baseline_days"]
    )  # start of the baseline window
    alerts = []  # what we found
    for (vendor, material), group in known.groupby(
        ["vendor_id", "material_id"]
    ):  # each vendor and material
        recent = group[group["goods_receipt_date"] > recent_start]  # the last 28 days
        baseline = group[
            (group["goods_receipt_date"] <= recent_start)
            & (group["goods_receipt_date"] > base_start)
        ]
        if len(recent) < cfg["leadtime_min_recent"] or len(baseline) < cfg["leadtime_min_baseline"]:
            continue  # not enough data to judge
        rise = (
            recent["lead_time_days"].mean() - baseline["lead_time_days"].mean()
        )  # change in average days
        if rise >= cfg["leadtime_rise_days"]:  # clearly slower
            severity = "urgent" if rise >= cfg["leadtime_urgent_days"] else "warn"
            alerts.append(
                make_alert(
                    "LEADTIME_DRIFT",
                    f"{vendor}|{material}",
                    severity,
                    as_of,
                    f"Lead time of {material} from {vendor} rose by {rise:.1f} days.",
                    {
                        "vendor_id": vendor,
                        "material_id": material,
                        "recent_avg_days": round(float(recent["lead_time_days"].mean()), 1),
                        "baseline_avg_days": round(float(baseline["lead_time_days"].mean()), 1),
                        "recent_receipts": int(len(recent)),
                        "baseline_receipts": int(len(baseline)),
                    },
                )
            )
    return alerts


# ---------------------------------------------------------------------------
# Rule 2: SCRAP_SPIKE
# ---------------------------------------------------------------------------
def detect_scrap_spike(t: dict, as_of: pd.Timestamp) -> list:
    """Alert when a product's scrap rate over the last 7 days is far above normal."""
    cfg = THRESHOLDS
    prod = t["production_orders"]
    known = prod[prod["actual_finish"] <= as_of]  # orders finished by today
    recent_start = as_of - pd.Timedelta(days=cfg["scrap_recent_days"])  # last 7 days
    base_start = recent_start - pd.Timedelta(days=cfg["scrap_baseline_days"])  # the 90 days before
    alerts = []
    for product, group in known.groupby("material_id"):  # each finished product
        recent = group[group["actual_start"] > recent_start]
        baseline = group[
            (group["actual_start"] <= recent_start) & (group["actual_start"] > base_start)
        ]
        if len(recent) < cfg["scrap_min_orders"] or len(baseline) < 20:
            continue  # not enough data
        recent_rate = recent["qty_scrap"].sum() / recent["qty_started"].sum()  # scrap share, recent
        base_rate = (
            baseline["qty_scrap"].sum() / baseline["qty_started"].sum()
        )  # scrap share, normal
        spread = baseline["scrap_rate"].std()  # how much single orders vary normally
        std_error = spread / math.sqrt(len(recent))  # how much a 7-day average should vary
        rise = recent_rate - base_rate  # how far above normal
        if rise >= cfg["scrap_min_rise"] and rise >= cfg["scrap_sigma"] * std_error:
            # find the batch behind it: the key batch with the highest scrap in the recent orders
            by_batch = recent.groupby("key_batch_id").agg(
                started=("qty_started", "sum"), scrapped=("qty_scrap", "sum")
            )
            by_batch["rate"] = by_batch["scrapped"] / by_batch["started"]
            worst_batch = (
                by_batch["rate"].idxmax() if len(by_batch) else None
            )  # the batch with the most scrap
            lot = t["inspection_lots"][
                t["inspection_lots"]["batch_id"] == worst_batch
            ]  # its inspection result
            vendor = lot["vendor_id"].iloc[0] if len(lot) else None  # who delivered it
            defect_rate = (
                (lot["defects_found"].iloc[0] / lot["sample_size"].iloc[0]) if len(lot) else None
            )
            severity = "urgent" if recent_rate >= 0.05 else "warn"
            alerts.append(
                make_alert(
                    "SCRAP_SPIKE",
                    product,
                    severity,
                    as_of,
                    f"Scrap of {product} is {recent_rate:.1%}, normal is {base_rate:.1%}.",
                    {
                        "product_id": product,
                        "recent_scrap_rate": round(float(recent_rate), 4),
                        "normal_scrap_rate": round(float(base_rate), 4),
                        "recent_orders": int(len(recent)),
                        "suspect_batch": worst_batch,
                        "suspect_vendor": vendor,
                        "suspect_batch_defect_rate": None
                        if defect_rate is None
                        else round(float(defect_rate), 3),
                    },
                )
            )
    return alerts


# ---------------------------------------------------------------------------
# Rule 3: STOCK_COVER_BREACH
# ---------------------------------------------------------------------------
def detect_stock_cover_breach(t: dict, as_of: pd.Timestamp) -> list:
    """Alert when stock is below half the safety stock for 3 days in a row."""
    cfg = THRESHOLDS
    snap = t["stock_snapshot"]
    days = cfg["stock_breach_days"]  # how many days in a row
    window = snap[
        (snap["snapshot_date"] > as_of - pd.Timedelta(days=days)) & (snap["snapshot_date"] <= as_of)
    ]
    window = window.merge(
        t["material_plant"], on=["material_id", "plant_id"]
    )  # add the safety stock
    window = window.assign(
        ratio=window["stock_qty"] / window["safety_stock_qty"]
    )  # stock / safety stock
    cons = t["consumption"]  # to work out how fast we use it
    alerts = []
    for (plant, material), group in window.groupby(["plant_id", "material_id"]):  # each stock
        if len(group) < days or not (group["ratio"] < cfg["stock_breach_ratio"]).all():
            continue  # not low on every one of the days
        latest = group.sort_values("snapshot_date").iloc[-1]  # today's row
        used = cons[
            (cons["material_id"] == material)
            & (cons["posting_date"] > as_of - pd.Timedelta(days=14))
            & (cons["posting_date"] <= as_of)
        ]["qty"].sum()  # used in 14 days (all plants)
        safety = latest["safety_stock_qty"]  # the safety stock of this plant and material
        cover = (
            None if used == 0 else round(float(latest["stock_qty"]) / (used / 14), 1)
        )  # days of cover
        severity = "urgent" if latest["ratio"] < 0.1 else "warn"
        alerts.append(
            make_alert(
                "STOCK_COVER_BREACH",
                f"{plant}|{material}",
                severity,
                as_of,
                f"Stock of {material} at {plant} is {latest['ratio']:.0%} of the safety stock.",
                {
                    "plant_id": plant,
                    "material_id": material,
                    "stock_qty": float(latest["stock_qty"]),
                    "safety_stock_qty": float(safety),
                    "stock_to_safety_ratio": round(float(latest["ratio"]), 3),
                    "days_of_cover_all_plants": cover,
                },
            )
        )
    return alerts


# ---------------------------------------------------------------------------
# Rule 4: PRICE_JUMP
# ---------------------------------------------------------------------------
def detect_price_jump(t: dict, as_of: pd.Timestamp) -> list:
    """Alert when the last 2 purchase prices are well above the usual price."""
    cfg = THRESHOLDS
    po = t["purchase_orders"]
    known = po[po["order_date"] <= as_of]  # the price is known when the order is placed
    alerts = []
    for (vendor, material), group in known.groupby(["vendor_id", "material_id"]):
        group = group.sort_values("order_date")  # oldest first
        recent = group.tail(2)  # the last two orders
        earlier = group.iloc[:-2]  # everything before them
        earlier = earlier[
            earlier["order_date"] > as_of - pd.Timedelta(days=cfg["price_baseline_days"])
        ]
        if len(earlier) < cfg["price_min_baseline"]:
            continue  # not enough history
        usual = earlier["unit_price"].median()  # the usual price
        now = recent["unit_price"].mean()  # the recent price
        change = now / usual - 1  # relative change
        if change >= cfg["price_jump_pct"]:
            alerts.append(
                make_alert(
                    "PRICE_JUMP",
                    f"{vendor}|{material}",
                    "urgent" if change >= 0.15 else "warn",
                    as_of,
                    f"Price of {material} from {vendor} is {change:.0%} above the usual price.",
                    {
                        "vendor_id": vendor,
                        "material_id": material,
                        "usual_price": round(float(usual), 3),
                        "recent_price": round(float(now), 3),
                        "change_pct": round(float(change), 3),
                    },
                )
            )
    return alerts


# ---------------------------------------------------------------------------
# Rule 5: MASTER_DATA_LEADTIME_GAP
# ---------------------------------------------------------------------------
def detect_master_data_gap(t: dict, as_of: pd.Timestamp) -> list:
    """Alert when someone sets a planned lead time far below the real lead time.

    This rule reads the CHANGE LOG (like SAP change documents), so a typing
    mistake is caught the day it is made. Only changes of the last 7 days count,
    so an old change does not alert again and again.
    """
    cfg = THRESHOLDS
    changes = t["material_changes"]
    if len(changes) == 0:
        return []  # no changes at all
    fresh = changes[
        (changes["field"] == "planned_lead_time_days")
        & (changes["change_date"] <= as_of)
        & (changes["change_date"] > as_of - pd.Timedelta(days=7))
    ]
    po = t["purchase_orders"]
    alerts = []
    for _, change in fresh.iterrows():  # every fresh change
        receipts = po[
            (po["material_id"] == change["material_id"])
            & po["gr_posting_date"].notna()
            & (po["gr_posting_date"] <= as_of)
        ].sort_values("goods_receipt_date")
        recent = receipts.tail(
            cfg["master_actual_receipts"]
        )  # the last 10 receipts of this material
        if len(recent) < 3:
            continue  # not enough real data to compare
        real = float(recent["lead_time_days"].median())  # the real lead time
        new_value = float(change["new_value"])  # what was typed
        if new_value < cfg["master_gap_ratio"] * real:  # far too short
            alerts.append(
                make_alert(
                    "MASTER_DATA_LEADTIME_GAP",
                    f"{change['plant_id']}|{change['material_id']}",
                    "urgent" if new_value < 0.3 * real else "warn",
                    as_of,
                    f"Planned lead time of {change['material_id']} at {change['plant_id']} was set to "
                    f"{new_value:.0f} days, but it really takes about {real:.0f} days.",
                    {
                        "material_id": change["material_id"],
                        "plant_id": change["plant_id"],
                        "old_value": float(change["old_value"]),
                        "new_value": new_value,
                        "real_median_days": real,
                        "change_date": change["change_date"].date().isoformat(),
                    },
                )
            )
    return alerts


def run_all_detectors(t: dict, as_of: pd.Timestamp) -> list:
    """Run every rule for one day and return all alerts together."""
    alerts = []  # everything found today
    for rule in (
        detect_leadtime_drift,
        detect_scrap_spike,
        detect_stock_cover_breach,
        detect_price_jump,
        detect_master_data_gap,
    ):  # the five rules
        alerts.extend(rule(t, as_of))  # collect what each rule found
    return alerts
