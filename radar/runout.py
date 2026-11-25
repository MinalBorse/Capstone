# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
radar/runout.py - for EVERY material at every plant: when will its stock fall below the safety level? (plain code; the numbers come from code)

THE QUESTION. radar/whatif.py can project one stock day by day. This module asks it for ALL stocks and sorts them by urgency, so a planner sees
what to look at first without knowing which vendor to try.

THREE MODES (measured against what really happened in 10 random factories, evaluation/run_runout_eval.py, docs/README_full.md section 12n)
    promised   every open order arrives on its promised date, nothing else (the old calculator; 69% of its warnings were false alarms)
    risk       each open order arrives when its vendor USUALLY delivers
    rhythm     'risk', and the usual ordering rhythm continues: further orders are placed as often and as large as the last ones (the default)

TWO TIERS, because a projection cannot be both precise and complete (sweep on the 10 tuning factories, docs/README_full.md section 12n)
    likely     the projected stock goes below the safety stock itself (margin 1.0): 69% of these warnings were right, 56% of the real events were caught
    possible   it goes below 1.5 times the safety stock: together with 'likely' it caught 84% of the real events, but only 43% of the warnings were right
A planner reads "likely" as "act now" and "possible" as "keep an eye on it". Both settings were rows of the tuning sweep; nothing was tuned further.

It is a projection with stated assumptions, not a promise: "if the usual ordering rhythm continues". It never changes any data.
"""

import pandas as pd

from radar import whatif

MODES = {
    "promised": {},
    "risk": {"risk_adjust": True},
    "rhythm": {"risk_adjust": True, "replenish": True},
}
LIKELY_MARGIN = 1.0  # warn when the projected stock is below this MULTIPLE of the safety stock
POSSIBLE_MARGIN = 1.5
USAGE_FACTOR = 1.0  # plan with exactly the recent daily use (1.1 and 1.2 were tried on the tuning factories and traded precision for recall)
HORIZON_DAYS = 60
URGENT_DAYS = 7  # below safety within a week
WATCH_DAYS = 30  # within a month


def warning_day(
    p: dict,
    margin: float = LIKELY_MARGIN,
    usage_factor: float = USAGE_FACTOR,
    horizon: int = HORIZON_DAYS,
) -> int | None:
    """The first day (1 = tomorrow) the projected stock is below margin x safety stock, planning with usage_factor x the recent daily use.
    It repeats the arithmetic of whatif.projection from the numbers that projection hands back, so margin 1.0 and factor 1.0 give its own answer."""
    level, threshold, usage = p["_stock"], p["_safety"] * margin, p["_usage"] * usage_factor
    for day in range(1, horizon + 1):
        level += p["_arrivals"].get(day, 0.0)  # arrivals first
        level -= usage  # then one day of use
        if level < threshold:
            return day
    return None


def runout_rows(
    tables: dict, as_of: pd.Timestamp, mode: str = "rhythm", horizon: int = HORIZON_DAYS
) -> list[dict]:
    """One row for every material at every plant that has stock data, most urgent first.
    status: 'below safety now', 'urgent' (likely below safety within 7 days), 'watch' (likely within 30 days), 'possible' (within 30 days if things go a bit worse), 'ok'."""
    options = MODES[mode]
    have = tables["stock_snapshot"][["plant_id", "material_id"]].drop_duplicates()
    wanted = tables["material_plant"][["plant_id", "material_id"]].merge(
        have, on=["plant_id", "material_id"]
    )
    rows = []
    for plant, material in sorted(map(tuple, wanted.values.tolist())):
        p = whatif.projection(tables, as_of, plant, material, horizon=horizon, **options)
        if p is None:
            continue
        likely = warning_day(p, LIKELY_MARGIN, horizon=horizon)
        possible = warning_day(p, POSSIBLE_MARGIN, horizon=horizon)
        if p["stock_now"] < p["safety_stock"]:
            status = "below safety now"
        elif likely is not None and likely <= URGENT_DAYS:
            status = "urgent"
        elif likely is not None and likely <= WATCH_DAYS:
            status = "watch"
        elif possible is not None and possible <= WATCH_DAYS:
            status = "possible"
        else:
            status = "ok"
        rows.append(
            {
                "plant_id": plant,
                "material_id": material,
                "status": status,
                "stock_now": p["stock_now"],
                "safety_stock": p["safety_stock"],
                "daily_usage": p["daily_usage"],
                "days_of_cover": p["days_of_cover"],
                "open_orders": p["open_orders"],
                "warning_day": likely,
                "warning_date": None
                if likely is None
                else f"{as_of + pd.Timedelta(days=likely):%Y-%m-%d}",
                "possible_day": possible,
                "basis": p["arrival_basis"],
            }
        )
    order = {"below safety now": 0, "urgent": 1, "watch": 2, "possible": 3, "ok": 4}
    rows.sort(
        key=lambda r: (
            order[r["status"]],
            r["warning_day"]
            if r["warning_day"] is not None
            else (r["possible_day"] if r["possible_day"] is not None else 10**6),
            r["material_id"],
        )
    )
    return rows


def summary_sentence(rows: list[dict]) -> str:
    """One plain sentence for the top of the page (and for readers that cannot read a table drawn as a picture)."""
    if not rows:
        return "There is no stock data to project."
    likely = [r for r in rows if r["status"] in ("below safety now", "urgent", "watch")]
    possible = [r for r in rows if r["status"] == "possible"]
    if not likely and not possible:
        return f"None of the {len(rows)} stocks is expected to fall below its safety level within {WATCH_DAYS} days."
    if not likely:
        return f"No stock is likely to fall below its safety level within {WATCH_DAYS} days, but {len(possible)} of {len(rows)} could if things go a bit worse."
    first = likely[0]
    when = (
        "is below its safety level now"
        if first["status"] == "below safety now"
        else f"is expected below its safety level on {first['warning_date']} (in {first['warning_day']} days)"
    )
    more = f" {len(possible)} more could if things go a bit worse." if possible else ""
    return f"{len(likely)} of {len(rows)} stocks are likely to fall below their safety level within {WATCH_DAYS} days. The first is {first['material_id']} at {first['plant_id']}, which {when}.{more}"


def runout_as_text(rows: list[dict], limit: int = 5) -> str:
    """A short text version for the agent and for people: the summary, then the most urgent stocks."""
    lines = [summary_sentence(rows)]
    shown = [r for r in rows if r["status"] != "ok"][: max(1, min(int(limit), 20))]
    for r in shown:
        if r["status"] == "below safety now":
            when = "it is below safety now"
        elif r["status"] == "possible":
            when = f"it could be below safety by day {r['possible_day']} if things go a bit worse"
        else:
            when = f"likely below safety on {r['warning_date']} (day {r['warning_day']})"
        lines.append(
            f"- {r['material_id']} at {r['plant_id']} [{r['status']}]: {when}; stock {r['stock_now']:.0f}, safety {r['safety_stock']:.0f}, use {r['daily_usage']:.0f} a day, {r['open_orders']} open orders."
        )
    if rows:
        lines.append(
            f"Basis: {rows[0]['basis']}. It assumes the usual ordering rhythm continues; it is a projection, not a promise."
        )
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# HOW THE TABLE IS SHOWN (the page only draws this; the logic is here so it can be tested)
# ---------------------------------------------------------------------------
STATUS_LABELS = {
    "below safety now": "Below safety now",
    "urgent": "Urgent (within 7 days)",
    "watch": "Watch (within 30 days)",
    "possible": "Possible (within 30 days)",
    "ok": "OK",
}
STATUS_COLOURS = {  # light backgrounds with dark text, so they stay readable in light and dark mode; the status words are always there too
    "Below safety now": "#f8d7da",
    "Urgent (within 7 days)": "#fde2c8",
    "Watch (within 30 days)": "#fff3cd",
    "Possible (within 30 days)": "#e3effd",
}
DASH = "\u2013"  # an en dash for "nothing to show", instead of the word None


def display_frame(rows: list[dict]) -> pd.DataFrame:
    """The table as a planner reads it: plain column names, a dash instead of None, a day number written as 'day 6'."""
    return pd.DataFrame(
        {
            "Material": [r["material_id"] for r in rows],
            "Plant": [r["plant_id"] for r in rows],
            "Status": [STATUS_LABELS[r["status"]] for r in rows],
            "Stock now": [round(r["stock_now"]) for r in rows],
            "Safety stock": [round(r["safety_stock"]) for r in rows],
            "Use per day": [round(r["daily_usage"]) for r in rows],
            "Days of cover": [  # text, so the table shows 2.4 and not 2.400000
                DASH if r["days_of_cover"] is None else f"{r['days_of_cover']:.1f}" for r in rows
            ],
            "Open orders": [r["open_orders"] for r in rows],
            "Likely below safety on": [
                DASH if r["warning_date"] is None else r["warning_date"] for r in rows
            ],
            "Possible by": [
                DASH if r["possible_day"] is None else f"day {r['possible_day']}" for r in rows
            ],
        }
    )


def status_style(label: str) -> str:
    """The CSS for one status cell (nothing for OK)."""
    colour = STATUS_COLOURS.get(label)
    return "" if colour is None else f"background-color: {colour}; color: #1f2937; font-weight: 600"
