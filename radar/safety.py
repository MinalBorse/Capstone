# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
radar/safety.py - safety: which inspections are overdue and how many near-misses happened? (plain code)

DEMONSTRATION DATA. The safety tables are INVENTED by the generator and are not connected to production. They hold NO PERSONAL DATA: a plant, an area, a fixed category, a severity from 1 to 3 and dates.
There is no name, no reporter and no free text, so nothing here can point to a person; personal_columns() checks that, and a test runs it on every safety table.

OVERDUE: an inspection scheduled and due at least 7 days ago and not done by the as-of day. NEAR-MISSES: counted from their event date; open until their closed date. Only what was known on the as-of day is used.
"""

import pandas as pd

from radar.purchasing import count_of

OVERDUE_DAYS = 7
DEMO = "DEMONSTRATION DATA: invented, not connected to production, no personal data."
PERSONAL_WORDS = (
    "name",
    "person",
    "employee",
    "worker",
    "operator",
    "reporter",
    "user",
    "email",
    "phone",
    "contact",
    "text",
    "comment",
    "description",
)


def personal_columns(t: dict) -> list[str]:
    """Every column of the safety tables whose name points to a person or to free text (the answer must be an empty list)."""
    found = []
    for table in ("safety_inspections", "near_misses"):
        if table in t:
            found += [
                f"{table}.{c}"
                for c in t[table].columns
                if any(w in c.lower() for w in PERSONAL_WORDS)
            ]
    return found


def safety_summary(t: dict, as_of: pd.Timestamp, days: int = 28) -> dict | None:
    """Overdue inspections, the near-misses of the last `days` days against the `days` before, and what is still open; None when the dataset has no safety tables."""
    if "safety_inspections" not in t or "near_misses" not in t:
        return None
    i = t["safety_inspections"]
    i = i[(i["scheduled_date"] <= as_of) & (i["due_date"] <= as_of)]
    open_due = i[i["done_date"].isna() | (i["done_date"] > as_of)]
    late = open_due[open_due["due_date"] <= as_of - pd.Timedelta(days=OVERDUE_DAYS)]
    overdue = [
        {
            "plant": plant,
            "area": area,
            "count": int(len(g)),
            "oldest_days": int((as_of - g["due_date"].min()).days),
        }
        for (plant, area), g in sorted(late.groupby(["plant_id", "area"]), key=lambda kv: kv[0])
    ]
    n = t["near_misses"]
    n = n[n["event_date"] <= as_of]
    cut = as_of - pd.Timedelta(days=days)
    recent = n[n["event_date"] > cut]
    previous = n[(n["event_date"] <= cut) & (n["event_date"] > cut - pd.Timedelta(days=days))]
    by_area = (
        recent.groupby(["plant_id", "area"]).size().sort_values(ascending=False, kind="stable")
    )
    return {
        "as_of": f"{as_of:%Y-%m-%d}",
        "days": days,
        "inspections_open": int(len(open_due)),
        "overdue": overdue,
        "near_misses_recent": int(len(recent)),
        "near_misses_previous": int(len(previous)),
        "near_misses_open": int((n["closed_date"].isna() | (n["closed_date"] > as_of)).sum()),
        "busiest_area": None
        if by_area.empty
        else {
            "plant": by_area.index[0][0],
            "area": by_area.index[0][1],
            "count": int(by_area.iloc[0]),
        },
        "categories": {
            k: int(v) for k, v in recent["category"].value_counts().sort_index().items()
        },
    }


def _near_misses(n: int) -> str:
    return f"{n} near-miss{'es' if n != 1 else ''}"


def safety_as_text(
    summary: dict | None, as_of: pd.Timestamp, alert_lines: list[str] | None = None
) -> str:
    if summary is None:
        return f"On {as_of:%Y-%m-%d} there is no safety data in this dataset; ask an admin to regenerate the practice data. {DEMO}"
    over = summary["overdue"]
    open_n = summary["inspections_open"]
    if open_n == 0:
        head = f"On {as_of:%Y-%m-%d}, every safety inspection that was due is done."
    else:
        head = f"On {as_of:%Y-%m-%d}, {count_of(open_n, 'safety inspection')} that {'was' if open_n == 1 else 'were'} due {'is' if open_n == 1 else 'are'} not done yet, {len(over)} area{'s' if len(over) != 1 else ''} overdue by a week or more."
    lines = [head]
    for o in over:
        lines.append(
            f"- Overdue: {o['area']} in plant {o['plant']}: {count_of(o['count'], 'inspection')}, the oldest by {o['oldest_days']} days."
        )
    busy = summary["busiest_area"]
    still_open = summary["near_misses_open"]
    lines.append(
        f"In the last {summary['days']} days there {'was' if summary['near_misses_recent'] == 1 else 'were'} {_near_misses(summary['near_misses_recent'])} ({summary['near_misses_previous']} in the {summary['days']} days before); {still_open} {'is' if still_open == 1 else 'are'} still open."
        + (
            ""
            if busy is None or busy["count"] < 2
            else f" Most were in {busy['area']} in plant {busy['plant']} ({busy['count']})."
        )
    )
    lines += list(alert_lines or [])
    lines.append(
        f"Basis: inspections due at least 7 days ago and not done; near-misses by their event date. It shows where to look, not why. {DEMO}"
    )
    return "\n".join(lines)


def safety_frame(summary: dict | None) -> pd.DataFrame:
    if summary is None:
        return pd.DataFrame()
    return pd.DataFrame(
        [
            {
                "Plant": o["plant"],
                "Area": o["area"],
                "Overdue inspections": o["count"],
                "Oldest (days)": o["oldest_days"],
            }
            for o in summary["overdue"]
        ]
    )
