# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
radar/briefing.py - the daily briefing: what does each department need to know this morning? (plain code; every number comes from the module that already computes it)

WHAT EACH DEPARTMENT GETS (least privilege: a briefing holds only what its department may see; admins get all three):
    Purchasing   open orders past their promised date (radar/purchasing.py), the three vendors to look at first (radar/vendor_risk.py), batches that look bad (radar/quality.py)
    Production   production orders starting in the next 7 days that are short of material or on watch (radar/readiness.py), batches that look bad (radar/quality.py)
    Logistics    stocks likely or possible to fall below safety (radar/runout.py), customers who should hear from us (radar/notice.py), stocks to raise or trim (radar/inventory.py)
A briefing NEVER holds customers or costs for Purchasing and Production, and never vendor scores or batches for Logistics.

THE NUMBERS ARE NOT RECOMPUTED HERE. Each item is one call to its source module and a sentence about the result, so a number in the briefing can only differ from its source by a mistake in this
file; the evaluation (evaluation/run_briefing_eval.py) checks exactly that, together with who sees what and the speed. The modules themselves were evaluated one by one.
"""

import pandas as pd

from radar import inventory, notice, purchasing, quality, readiness, runout, vendor_risk
from radar.purchasing import count_of

SECTIONS = {
    "Purchasing": ("overdue", "vendors", "batches"),
    "Production": ("readiness", "batches"),
    "Logistics": ("runout", "notices", "inventory"),
}


def _overdue(tables: dict, as_of: pd.Timestamp) -> dict:
    late = purchasing.find_overdue(tables, as_of)
    summary = purchasing.overdue_by_vendor(late)
    detail = purchasing.overdue_sentence(summary) if summary else "nothing is overdue"
    return {
        "key": "overdue",
        "label": "Open orders past their date",
        "value": int(len(late)),
        "detail": f"{count_of(len(late), 'order')} from {count_of(len(summary), 'vendor')}. {detail}",
    }


def _vendors(tables: dict, as_of: pd.Timestamp) -> dict:
    top = vendor_risk.rank_vendors(tables, as_of)[:3]
    return {
        "key": "vendors",
        "label": "Vendors to look at first",
        "value": len(top),
        "detail": ", ".join(f"{r['vendor_id']} (score {r['score']:.2f})" for r in top) or "none",
        "top": [r["vendor_id"] for r in top],
    }


def _batches(tables: dict, as_of: pd.Timestamp) -> dict:
    rows = quality.suspects(tables, as_of)
    detail = (
        "no batch looks bad"
        if not rows
        else f"worst: batch {rows[0]['batch_id']} ({rows[0]['vendor_id'] or 'vendor not found'}), scrap {rows[0]['scrap']:.1%}"
    )
    return {
        "key": "batches",
        "label": "Batches that look bad",
        "value": len(rows),
        "detail": f"{len(rows)} batch{'es' if len(rows) != 1 else ''}: {detail}"
        if rows
        else detail,
    }


def _readiness(tables: dict, as_of: pd.Timestamp) -> dict:
    rows = readiness.look_ahead(tables, as_of)
    short = [r for r in rows if r["tier"] == "short"]
    watch = [r for r in rows if r["tier"] == "watch"]
    return {
        "key": "readiness",
        "label": "Production orders short of material",
        "value": len(short),
        "watch": len(watch),
        "detail": f"{len(short)} short and {len(watch)} on watch, of {count_of(len(rows), 'order')} starting in the next {readiness.HORIZON_DAYS} days",
    }


def _runout(tables: dict, as_of: pd.Timestamp) -> dict:
    rows = runout.runout_rows(tables, as_of)
    likely = [r for r in rows if r["status"] in ("below safety now", "urgent", "watch")]
    possible = [r for r in rows if r["status"] == "possible"]
    return {
        "key": "runout",
        "label": "Stocks likely to fall below safety",
        "value": len(likely),
        "possible": len(possible),
        "detail": f"{len(likely)} likely and {len(possible)} possible, of {count_of(len(rows), 'stock')}, within 30 days",
    }


def _notices(tables: dict, as_of: pd.Timestamp) -> dict:
    watch = notice.watch_orders(tables, as_of)
    customers = notice.customers_to_inform(tables, watch)
    return {
        "key": "notices",
        "label": "Customers who should hear from us",
        "value": len(customers),
        "orders": int(len(watch)),
        "detail": f"{count_of(len(customers), 'customer')} with {count_of(len(watch), 'order')} due on or after a likely shortage",
    }


def _inventory(tables: dict, as_of: pd.Timestamp) -> dict:
    rows = inventory.stock_advice(tables, as_of)
    raise_ = sum(1 for r in rows if r["advice"] == "raise")
    trim = sum(1 for r in rows if r["advice"] == "trim")
    excess = sum(1 for r in rows if r["excess"])
    return {
        "key": "inventory",
        "label": "Stocks to raise",
        "value": raise_,
        "trim": trim,
        "excess": excess,
        "detail": f"{raise_} to raise, {trim} too high, {excess} with excess on hand, of {count_of(len(rows), 'stock')}",
    }


BUILDERS = {
    "overdue": _overdue,
    "vendors": _vendors,
    "batches": _batches,
    "readiness": _readiness,
    "runout": _runout,
    "notices": _notices,
    "inventory": _inventory,
}


def build(tables: dict, as_of: pd.Timestamp, department: str) -> list[dict]:
    """The items of a department's briefing (admins, department 'All': every section once)."""
    keys: list[str] = []
    for name in SECTIONS if department == "All" else [department]:
        keys += [k for k in SECTIONS[name] if k not in keys]
    return [BUILDERS[k](tables, as_of) for k in keys]


def briefing_as_text(items: list[dict], as_of: pd.Timestamp, department: str) -> str:
    """The briefing as plain text for the agent and for people."""
    who = "all departments" if department == "All" else department
    lines = [f"Daily briefing for {who} on {as_of:%Y-%m-%d}:"]
    lines += [
        f"- {item['label']}: {item['value']}. {item['detail'][0].upper() + item['detail'][1:]}."
        for item in items
    ]
    lines.append(
        "Basis: each line comes from the module that works the number out (see its page). A briefing tells you where to look first; it decides nothing."
    )
    return "\n".join(lines)


def briefing_frame(items: list[dict]) -> pd.DataFrame:
    return pd.DataFrame(
        [{"What": i["label"], "Now": i["value"], "Detail": i["detail"]} for i in items]
    )
