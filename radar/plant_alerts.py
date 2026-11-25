# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
radar/plant_alerts.py - three rules for the DEMONSTRATION data of maintenance and safety, in their OWN registry (plain code; the numbers come from code)

    BREAKDOWN_SPIKE      a line broke down far more than usual: its breakdown hours of the last 28 days are at least 3 times its average per 28 days over the 180 days before, and at least 12 hours
    INSPECTION_OVERDUE   a safety inspection of a plant's area was due at least 7 days ago and is not done
    NEAR_MISS_SPIKE      an area had far more near-misses than usual: at least 4 in the last 28 days and at least 3 times its average per 28 days over the 180 days before (the average counts as at least 1)

THE SETTINGS were fixed before the rules were measured (evaluation/simulation_targets.py, DEMOS) and were not changed. The two spike rules say nothing until 208 days of data exist (28 recent + 180 baseline).

DEMONSTRATION DATA. The maintenance and safety tables are INVENTED by the generator (datasets/ebike/generate.py) and are not connected to production: a breakdown does not delay a production order and a near-miss is not
caused by anything in the factory. The rules show how such a module would work and be tested. They hold no personal data: the tables have a plant, an area, a line, a category and dates, nothing else.

Own registry, like the logistics rules: the older rules are scored against the answer key with every unexplained alert counted as a false alarm, and their registered results must not move.
A dataset made before these tables existed has none of them: the rules then say nothing and the text says why. Only what was known on the as-of day is used (a downtime counts from the day it was scheduled,
an inspection is done only on or after its done date, a near-miss from its event date).
"""

import pandas as pd

from radar import detectors
from radar.purchasing import count_of

RECENT_DAYS = 28
BASELINE_DAYS = 180
SPIKE_TIMES = 3.0
MIN_BREAKDOWN_HOURS = 12.0
OVERDUE_DAYS = 7
MIN_NEAR_MISSES = 4
MIN_HISTORY_DAYS = RECENT_DAYS + BASELINE_DAYS

NEW_TYPES = {
    "BREAKDOWN_SPIKE": "Production",
    "INSPECTION_OVERDUE": "Production",
    "NEAR_MISS_SPIKE": "Production",
}
TABLES = ("machine_downtime", "safety_inspections", "near_misses")


def has_plant_data(t: dict) -> bool:
    return all(name in t for name in TABLES)


def _history_days(t: dict, as_of: pd.Timestamp) -> int:
    return int((as_of - t["production_orders"]["planned_start"].min()).days)


def detect_breakdown_spike(t: dict, as_of: pd.Timestamp) -> list:
    """Alert when a line's breakdown hours of the last 28 days are far above its usual."""
    if "machine_downtime" not in t or _history_days(t, as_of) < MIN_HISTORY_DAYS:
        return []
    d = t["machine_downtime"]
    d = d[
        (d["kind"] == "breakdown") & (d["scheduled_date"] <= as_of) & (d["downtime_date"] <= as_of)
    ]
    cut = as_of - pd.Timedelta(days=RECENT_DAYS)
    alerts = []
    for line, group in d.groupby("line_id"):
        recent = float(group.loc[group["downtime_date"] > cut, "hours"].sum())
        base = float(
            group.loc[
                (group["downtime_date"] <= cut)
                & (group["downtime_date"] > cut - pd.Timedelta(days=BASELINE_DAYS)),
                "hours",
            ].sum()
        )
        usual = base * RECENT_DAYS / BASELINE_DAYS
        if recent >= MIN_BREAKDOWN_HOURS and recent >= SPIKE_TIMES * usual:
            alerts.append(
                detectors.make_alert(
                    "BREAKDOWN_SPIKE",
                    line,
                    "urgent" if recent >= 2 * MIN_BREAKDOWN_HOURS else "warn",
                    as_of,
                    f"Line {line} lost {recent:g} hours to breakdowns in the last 28 days; usually {usual:.1f}.",
                    {
                        "line": line,
                        "recent_hours": round(recent, 1),
                        "usual_hours_per_28_days": round(usual, 2),
                    },
                )
            )
    return alerts


def detect_inspection_overdue(t: dict, as_of: pd.Timestamp) -> list:
    """Alert when a safety inspection of an area was due a week ago or more and is not done."""
    if "safety_inspections" not in t:
        return []
    i = t["safety_inspections"]
    i = i[
        (i["scheduled_date"] <= as_of) & (i["due_date"] <= as_of - pd.Timedelta(days=OVERDUE_DAYS))
    ]
    open_ = i[i["done_date"].isna() | (i["done_date"] > as_of)]
    alerts = []
    for (plant, area), group in open_.groupby(["plant_id", "area"]):
        oldest = int((as_of - group["due_date"].min()).days)
        alerts.append(
            detectors.make_alert(
                "INSPECTION_OVERDUE",
                f"{plant}|{area}",
                "urgent" if oldest >= 4 * OVERDUE_DAYS else "warn",
                as_of,
                f"{count_of(len(group), 'safety inspection')} of {area} in plant {plant} {'is' if len(group) == 1 else 'are'} overdue, the oldest by {oldest} days.",
                {
                    "plant": plant,
                    "area": area,
                    "overdue_inspections": int(len(group)),
                    "oldest_days": oldest,
                },
            )
        )
    return alerts


def detect_near_miss_spike(t: dict, as_of: pd.Timestamp) -> list:
    """Alert when an area had far more near-misses in the last 28 days than usual."""
    if "near_misses" not in t or _history_days(t, as_of) < MIN_HISTORY_DAYS:
        return []
    n = t["near_misses"]
    n = n[n["event_date"] <= as_of]
    cut = as_of - pd.Timedelta(days=RECENT_DAYS)
    alerts = []
    for (plant, area), group in n.groupby(["plant_id", "area"]):
        recent = int((group["event_date"] > cut).sum())
        base = int(
            (
                (group["event_date"] <= cut)
                & (group["event_date"] > cut - pd.Timedelta(days=BASELINE_DAYS))
            ).sum()
        )
        usual = base * RECENT_DAYS / BASELINE_DAYS
        if recent >= MIN_NEAR_MISSES and recent >= SPIKE_TIMES * max(usual, 1.0):
            alerts.append(
                detectors.make_alert(
                    "NEAR_MISS_SPIKE",
                    f"{plant}|{area}",
                    "urgent" if recent >= 2 * MIN_NEAR_MISSES else "warn",
                    as_of,
                    f"{area} in plant {plant} had {recent} near-misses in the last 28 days; usually {usual:.1f}.",
                    {
                        "plant": plant,
                        "area": area,
                        "recent": recent,
                        "usual_per_28_days": round(usual, 2),
                    },
                )
            )
    return alerts


def run_plant_detectors(t: dict, as_of: pd.Timestamp) -> list:
    """Run the three rules for one day (the tables must have been through detectors.prepare)."""
    alerts: list = []
    for rule in (detect_breakdown_spike, detect_inspection_overdue, detect_near_miss_spike):
        alerts.extend(rule(t, as_of))
    return alerts


def alerts_as_text(alerts: list, as_of: pd.Timestamp, t: dict) -> str:
    """The rules of one day as plain text (always marked as demonstration data)."""
    note = (
        ""
        if has_plant_data(t)
        else " This dataset has no maintenance and safety data, so these rules said nothing; ask an admin to regenerate the practice data to get it."
    )
    demo = " DEMONSTRATION DATA: invented, not connected to production."
    if not alerts:
        return f"On {as_of:%Y-%m-%d} none of the three plant rules fires (a line breaking down, an overdue safety inspection, a cluster of near-misses).{demo}{note}"
    lines = [
        f"On {as_of:%Y-%m-%d}, {count_of(len(alerts), 'plant rule')} fire{'s' if len(alerts) == 1 else ''}:"
    ]
    lines += [
        f"- {a['alert_type'].replace('_', ' ').title()} ({a['severity']}): {a['message']}"
        for a in alerts
    ]
    lines.append(
        "Basis: each rule compares the last 28 days with the 180 days before, or counts what is overdue. It says where to look, not why."
        + demo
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
