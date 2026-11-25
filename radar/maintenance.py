# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
radar/maintenance.py - machine downtime: how much scheduled time did each line lose, and which production orders will planned maintenance touch? (plain code)

DEMONSTRATION DATA. The downtime table is INVENTED by the generator and is not connected to production: a breakdown does not delay a production order. This view shows how such a module would look.

THE SCHEDULED TIME of a line is 16 hours (two shifts) for every day on which it had a production order in the period. THE TIME LOST is the hours of planned maintenance plus the hours of breakdown that were
known on the as-of day (a downtime is known from the day it was scheduled: planned maintenance 28 days ahead, a breakdown when it happens). THE SHARE LOST is the second over the first.
THE ORDERS TOUCHED are the production orders planned on a line on a day of planned maintenance that is already scheduled, in the next 14 days, and not started: they will have to move or be done on the other line.
Only what was known on the as-of day is used.
"""

import pandas as pd

from radar.purchasing import count_of

SCHEDULED_HOURS_PER_DAY = 16.0
DEMO = "DEMONSTRATION DATA: invented, not connected to production."


def downtime_summary(t: dict, as_of: pd.Timestamp, days: int = 28, ahead: int = 14) -> dict | None:
    """The lines with their time lost and the planned maintenance ahead, or None when the dataset has no downtime table."""
    if "machine_downtime" not in t:
        return None
    d = t["machine_downtime"]
    known = d[(d["scheduled_date"] <= as_of) & (d["downtime_date"] <= as_of)]
    orders = t["production_orders"]
    start = as_of - pd.Timedelta(days=days)
    rows = []
    for line in sorted(orders["line_id"].unique()):
        mine_orders = orders[
            (orders["line_id"] == line)
            & (orders["planned_start"] > start)
            & (orders["planned_start"] <= as_of)
        ]
        scheduled = SCHEDULED_HOURS_PER_DAY * mine_orders["planned_start"].nunique()
        mine = known[(known["line_id"] == line) & (known["downtime_date"] > start)]
        planned = float(mine.loc[mine["kind"] == "planned maintenance", "hours"].sum())
        breakdown = float(mine.loc[mine["kind"] == "breakdown", "hours"].sum())
        coming = d[
            (d["line_id"] == line)
            & (d["kind"] == "planned maintenance")
            & (d["scheduled_date"] <= as_of)
            & (d["downtime_date"] > as_of)
            & (d["downtime_date"] <= as_of + pd.Timedelta(days=ahead))
        ]
        touched = orders[
            (orders["line_id"] == line)
            & orders["planned_start"].isin(coming["downtime_date"])
            & (orders["actual_start"].isna() | (orders["actual_start"] > as_of))
        ]
        rows.append(
            {
                "line": line,
                "plant": line.split("-")[0],
                "scheduled_hours": scheduled,
                "planned_hours": planned,
                "breakdown_hours": breakdown,
                "share_lost": round((planned + breakdown) / scheduled, 4) if scheduled else 0.0,
                "next_maintenance": [f"{x:%Y-%m-%d}" for x in sorted(coming["downtime_date"])],
                "orders_touched": sorted(touched["order_id"]),
            }
        )
    total_scheduled = sum(r["scheduled_hours"] for r in rows)
    return {
        "as_of": f"{as_of:%Y-%m-%d}",
        "days": days,
        "ahead": ahead,
        "lines": rows,
        "share_lost": round(
            sum(r["planned_hours"] + r["breakdown_hours"] for r in rows) / total_scheduled, 4
        )
        if total_scheduled
        else 0.0,
    }


def downtime_as_text(
    summary: dict | None, as_of: pd.Timestamp, alert_lines: list[str] | None = None
) -> str:
    if summary is None:
        return f"On {as_of:%Y-%m-%d} there is no machine downtime data in this dataset; ask an admin to regenerate the practice data. {DEMO}"
    rows = summary["lines"]
    worst = max(rows, key=lambda r: (r["share_lost"], r["line"])) if rows else None
    breakdown = sum(r["breakdown_hours"] for r in rows)
    touched = sum(len(r["orders_touched"]) for r in rows)
    head = f"On {as_of:%Y-%m-%d}, over the last {summary['days']} days the lines lost {summary['share_lost']:.1%} of their scheduled time to downtime ({breakdown:g} hours of breakdown)"
    if worst:
        head += f"; the worst is line {worst['line']} with {worst['share_lost']:.1%}"
    lines = [
        head
        + f". Planned maintenance in the next {summary['ahead']} days touches {count_of(touched, 'production order')}."
    ]
    for r in rows:
        if r["next_maintenance"]:
            lines.append(
                f"- Line {r['line']}: maintenance on {', '.join(r['next_maintenance'])}; {count_of(len(r['orders_touched']), 'order')} planned on {'that day' if len(r['next_maintenance']) == 1 else 'those days'} will have to move."
            )
    lines += list(alert_lines or [])
    lines.append(
        f"Basis: 16 scheduled hours per line and day with an order; planned maintenance and breakdowns known on the day. It shows exposure, not delay: {DEMO}"
    )
    return "\n".join(lines)


def downtime_frame(summary: dict | None) -> pd.DataFrame:
    if summary is None:
        return pd.DataFrame()
    return pd.DataFrame(
        [
            {
                "Line": r["line"],
                "Scheduled hours": r["scheduled_hours"],
                "Planned maintenance (h)": r["planned_hours"],
                "Breakdown (h)": r["breakdown_hours"],
                "Share of time lost": f"{r['share_lost']:.1%}",
                "Next maintenance": ", ".join(r["next_maintenance"]) or "-",
                "Orders touched": len(r["orders_touched"]),
            }
            for r in summary["lines"]
        ]
    )
