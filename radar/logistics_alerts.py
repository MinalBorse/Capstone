# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
radar/logistics_alerts.py - three logistics rules, in their OWN registry (plain code; the numbers come from code)

    CARRIER_DELAY      a carrier takes clearly longer from shipping to delivery than it usually does
    FREIGHT_COST_JUMP  a carrier charges clearly more per unit shipped than it usually does
    BACKLOG_AGE        one customer has several orders waiting for a long time, and they are most of all the orders waiting

THE SETTINGS were fixed before the rules were measured (evaluation/simulation_targets.py, LOGISTICS). The carrier and freight rules were NOT changed. The backlog rule was AMENDED once, on the tuning
factories only, after its first version (3 orders and 3 times the median over all customers) raised 16 false alarms in a single factory during the natural summer backlog, when a few customers reach 3 by chance;
the amendment is recorded in evaluation/simulation_targets.py and docs/SIMULATION_AND_TESTING_LOG.md (A16). The settings now are:
    carrier delay   mean days from shipping to delivery of the last 14 days (deliveries already delivered) at least 1.0 day above the 90 days before; 10+ recent and 30+ baseline deliveries
    freight jump    freight cost per unit shipped in the last 14 days at least 15% above the 90 days before; 10+ recent and 30+ baseline shipments
    backlog         at least 3 open orders older than 14 days, and at least half of ALL the open orders older than 14 days are this customer's (a shortage that hits everybody is not one customer's backlog)

WHY A SEPARATE REGISTRY. The five older rules are scored against the answer key (every alert nobody can explain is a false alarm), and their registered results must not move. These three have their
own evaluation (evaluation/run_logistics_eval.py). They are shown on the Planning desk and through a tool; they are not yet stored with the other alerts or explained by the cause finder.

A dataset made before the carrier columns existed has no carrier and no delivery date: the first two rules then say nothing (and the page says why); the backlog rule still works.
Only what was known on the as-of day is used: a delivery counts only once delivered, an order is closed only by a shipment made on or before the as-of day.
"""

import pandas as pd

from radar import detectors
from radar.purchasing import count_of

RECENT_DAYS = 14
BASELINE_DAYS = 90
MIN_RECENT = 10
MIN_BASELINE = 30
DELAY_DAYS = 1.0
FREIGHT_RISE = 0.15
STALE_DAYS = 14
MIN_STALE = 3
SHARE = 0.5

NEW_TYPES = {
    "CARRIER_DELAY": "Logistics",
    "FREIGHT_COST_JUMP": "Logistics",
    "BACKLOG_AGE": "Logistics",
}


def has_carrier_data(t: dict) -> bool:
    return {"carrier", "delivery_date"} <= set(t["deliveries"].columns)


def detect_carrier_delay(t: dict, as_of: pd.Timestamp) -> list:
    """Alert when a carrier's recent transit time is clearly longer than its usual one."""
    if not has_carrier_data(t):
        return []
    d = t["deliveries"]
    known = d[
        d["delivery_date"] <= as_of
    ]  # delivered by today: only then is the transit time known
    known = known.assign(transit=(known["delivery_date"] - known["ship_date"]).dt.days)
    cut = as_of - pd.Timedelta(days=RECENT_DAYS)
    alerts = []
    for carrier, group in known.groupby("carrier"):
        recent = group[group["delivery_date"] > cut]
        base = group[
            (group["delivery_date"] <= cut)
            & (group["delivery_date"] > as_of - pd.Timedelta(days=BASELINE_DAYS))
        ]
        if len(recent) < MIN_RECENT or len(base) < MIN_BASELINE:
            continue
        rise = float(recent["transit"].mean() - base["transit"].mean())
        if rise >= DELAY_DAYS:
            alerts.append(
                detectors.make_alert(
                    "CARRIER_DELAY",
                    carrier,
                    "urgent" if rise >= 3 * DELAY_DAYS else "warn",
                    as_of,
                    f"Carrier {carrier} now takes {recent['transit'].mean():.1f} days to deliver, usually {base['transit'].mean():.1f} ({rise:+.1f} days).",
                    {
                        "carrier": carrier,
                        "recent_days": round(float(recent["transit"].mean()), 2),
                        "usual_days": round(float(base["transit"].mean()), 2),
                        "recent_deliveries": int(len(recent)),
                        "usual_deliveries": int(len(base)),
                    },
                )
            )
    return alerts


def detect_freight_jump(t: dict, as_of: pd.Timestamp) -> list:
    """Alert when a carrier's recent freight cost per unit is clearly higher than its usual one."""
    if not has_carrier_data(t):
        return []
    d = t["deliveries"]
    shipped = d[d["ship_date"] <= as_of]  # the cost is known when the goods are shipped
    cut = as_of - pd.Timedelta(days=RECENT_DAYS)
    alerts = []
    for carrier, group in shipped.groupby("carrier"):
        recent = group[group["ship_date"] > cut]
        base = group[
            (group["ship_date"] <= cut)
            & (group["ship_date"] > as_of - pd.Timedelta(days=BASELINE_DAYS))
        ]
        if len(recent) < MIN_RECENT or len(base) < MIN_BASELINE:
            continue
        now = float(recent["freight_cost"].sum() / recent["qty_shipped"].sum())
        usual = float(base["freight_cost"].sum() / base["qty_shipped"].sum())
        if usual > 0 and now >= usual * (1 + FREIGHT_RISE):
            alerts.append(
                detectors.make_alert(
                    "FREIGHT_COST_JUMP",
                    carrier,
                    "urgent" if now >= usual * (1 + 2 * FREIGHT_RISE) else "warn",
                    as_of,
                    f"Carrier {carrier} now charges {now:.3f} per unit, usually {usual:.3f} ({now / usual - 1:+.0%}).",
                    {
                        "carrier": carrier,
                        "recent_per_unit": round(now, 4),
                        "usual_per_unit": round(usual, 4),
                        "recent_shipments": int(len(recent)),
                        "usual_shipments": int(len(base)),
                    },
                )
            )
    return alerts


def stale_orders_by_customer(t: dict, as_of: pd.Timestamp) -> pd.Series:
    """For every customer, the number of open orders older than STALE_DAYS on the as-of day (zero included)."""
    orders = t["sales_orders"]
    orders = orders[orders["order_date"] <= as_of]
    shipped = set(t["deliveries"].loc[t["deliveries"]["ship_date"] <= as_of, "sales_order_id"])
    open_ = orders[~orders["sales_order_id"].isin(shipped)]
    stale = open_[(as_of - open_["order_date"]).dt.days >= STALE_DAYS]
    counts = stale.groupby("customer_id").size()
    everyone = (
        t["customers"]["customer_id"]
        if "customers" in t
        else pd.Series(sorted(orders["customer_id"].unique()))
    )
    return counts.reindex(everyone, fill_value=0).astype(int)


def detect_backlog_age(t: dict, as_of: pd.Timestamp) -> list:
    """Alert when one customer has several orders waiting for a long time and they are most of all the orders waiting that long."""
    counts = stale_orders_by_customer(t, as_of)
    total = int(counts.sum()) if len(counts) else 0
    alerts = []
    for customer, n in counts.items():
        if total and n >= MIN_STALE and n / total >= SHARE:
            orders = t["sales_orders"]
            shipped = set(
                t["deliveries"].loc[t["deliveries"]["ship_date"] <= as_of, "sales_order_id"]
            )
            mine = orders[
                (orders["customer_id"] == customer)
                & (orders["order_date"] <= as_of)
                & ~orders["sales_order_id"].isin(shipped)
            ]
            oldest = int((as_of - mine["order_date"]).dt.days.max())
            alerts.append(
                detectors.make_alert(
                    "BACKLOG_AGE",
                    customer,
                    "urgent" if oldest >= 3 * STALE_DAYS else "warn",
                    as_of,
                    f"Customer {customer} has {count_of(int(n), 'order')} waiting for {STALE_DAYS} days or more (the oldest {oldest} days): {n / total:.0%} of all the orders waiting that long.",
                    {
                        "customer": customer,
                        "stale_orders": int(n),
                        "oldest_days": oldest,
                        "all_stale_orders": total,
                    },
                )
            )
    return alerts


def run_logistics_detectors(t: dict, as_of: pd.Timestamp) -> list:
    """Run the three logistics rules for one day (the tables must have been through detectors.prepare)."""
    alerts: list = []
    for rule in (detect_carrier_delay, detect_freight_jump, detect_backlog_age):
        alerts.extend(rule(t, as_of))
    return alerts


def alerts_as_text(alerts: list, as_of: pd.Timestamp, t: dict) -> str:
    """The logistics alerts of one day as plain text for the agent and for people."""
    note = (
        ""
        if has_carrier_data(t)
        else " This dataset has no carrier data, so the carrier rules said nothing; ask an admin to regenerate the practice data to get them."
    )
    if not alerts:
        return f"On {as_of:%Y-%m-%d} none of the three logistics rules fires (slower carrier, dearer carrier, one customer's backlog).{note}"
    lines = [
        f"On {as_of:%Y-%m-%d}, {count_of(len(alerts), 'logistics rule')} fire{'s' if len(alerts) == 1 else ''}:"
    ]
    lines += [
        f"- {a['alert_type'].replace('_', ' ').title()} ({a['severity']}): {a['message']}"
        for a in alerts
    ]
    lines.append(
        "Basis: each rule compares the last 14 days with the 90 days before (a customer's backlog with the other customers). A rule that fires says where to look; it does not say why."
        + note
    )
    return "\n".join(lines)


def alerts_frame(alerts: list) -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "Rule": a["alert_type"].replace("_", " ").title(),
                "About": a["entity"],
                "Severity": a["severity"],
                "What": a["message"],
            }
            for a in alerts
        ]
    )
