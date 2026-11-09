"""
analytics.py - business calculations that must ALWAYS be correct.

Lesson learned from testing the agent:
    When the AI wrote the comparison SQL itself, it sometimes sorted by the
    wrong number, used reserved words as column names, or made formula
    mistakes. Four runs of the same question gave four different answers.

So the important calculations live HERE, in normal tested Python code.
    - The agent's compare_segments tool uses compare_segments() below.
    - The "Data overview" page uses the same functions.
The AI still DECIDES what to investigate; the code does the MATH.

THE SPRINT 3 CONCEPTS USED HERE
    Agent + reliable tools  -> the agent chooses WHAT to compare; this tested
                               code does the calculation                    (Parts 1, 5)
    Agent vs pipeline       -> the same functions feed the agent's tool AND
                               the fixed "Data overview" page (a pipeline)  (Part 1)
    Errors as observations  -> a wrong month or dimension raises ValueError;
                               tools.py returns it to the agent as text     (Part 1)
    Guardrail: whitelist    -> DIMENSIONS: only these exact columns can reach
                               the SQL                                      (Part 2)

WHO USES IT
    tools.py compare_segments   -> compare_segments(), comparison_to_text()
    views/overview.py           -> monthly_kpis(), compare_segments(), table_overview()
    views/ask.py                -> latest_order_date() ("Data up to" badge)
    evaluation/golden_set.py    -> compare_segments(): the exam's answer keys
"""

import re
from dataclasses import dataclass
from datetime import date, timedelta

import pandas as pd

from app.database import DatabaseMissingError, fetch, query_df

# ---------------------------------------------------------------------------
# Shared metric formulas (the same definitions as in the prompt)
# ---------------------------------------------------------------------------
# These are pieces of SQL. "i" = order_items, "p" = products.
REVENUE_SQL = "i.quantity * i.unit_price * (1 - i.discount_pct)"  # after discount
COST_SQL = "i.quantity * p.unit_cost"
GROSS_SALES_SQL = "i.quantity * i.unit_price"  # before discount
DISCOUNT_SQL = "i.quantity * i.unit_price * i.discount_pct"

# The dimensions the agent may compare by.
# Key   = the word the agent uses ("territory")
# Value = the real SQL column       ("c.territory")
# This is a WHITELIST: only these exact columns can ever reach the SQL,
# so a bad value from the AI can never become dangerous SQL.
DIMENSIONS = {
    "territory": "c.territory",
    "customer": "c.customer_name",
    "product": "p.product_name",
    "category": "p.category",
}

# The joins every calculation needs: order lines -> orders -> customers, products
BASE_JOIN = """
    FROM order_items i
    JOIN orders o USING (order_id)
    JOIN customers c USING (customer_id)
    JOIN products p USING (product_id)
"""


# ---------------------------------------------------------------------------
# Dates
# ---------------------------------------------------------------------------
@dataclass
class Periods:
    """The two months we compare.

    previous_start <= previous month < last_start <= last month < this_month_start
    """

    previous_start: date
    last_start: date
    this_month_start: date

    @property
    def last_label(self) -> str:
        return self.last_start.strftime("%B %Y")  # e.g. "September 2026"

    @property
    def previous_label(self) -> str:
        return self.previous_start.strftime("%B %Y")  # e.g. "August 2026"


def get_periods(today: date | None = None) -> Periods:
    """Work out 'last full month' and 'the month before it'.

    Trick: go to day 1 of a month, then step back one day -> you land on
    the last day of the previous month, whatever its length.
    """
    today = today or date.today()
    this_month_start = today.replace(day=1)
    last_start = (this_month_start - timedelta(days=1)).replace(day=1)
    previous_start = (last_start - timedelta(days=1)).replace(day=1)
    return Periods(previous_start, last_start, this_month_start)


def periods_for_month(month: str, today: date | None = None) -> Periods:
    """The periods for one chosen month, written as "YYYY-MM" (e.g. "2026-08").

    Compares that month with the month before it. Added after the second AI
    review (R2-10): before this, every "why" question compared LAST month,
    so "why did margin drop in March?" got an answer about the wrong months.

    Raises ValueError with a clear message if the month is wrong or not finished.
    """
    # Exactly 4 digits, a dash, 2 digits (so "26-3" or "March" are refused)
    if not re.fullmatch(r"\d{4}-\d{2}", month or ""):
        raise ValueError(f"'{month}' is not a valid month. Write it as YYYY-MM, e.g. 2026-08.")
    try:
        chosen_start = date(int(month[:4]), int(month[5:]), 1)
    except ValueError:  # e.g. month 13
        raise ValueError(
            f"'{month}' is not a valid month. Write it as YYYY-MM, e.g. 2026-08."
        ) from None

    current_month_start = (today or date.today()).replace(day=1)
    if chosen_start >= current_month_start:
        raise ValueError(
            f"{chosen_start:%B %Y} is not finished yet, so it cannot be compared fairly."
        )

    # The month after the chosen one: go far enough into the next month, then back to day 1.
    end = (chosen_start + timedelta(days=32)).replace(day=1)
    previous_start = (chosen_start - timedelta(days=1)).replace(day=1)
    return Periods(previous_start, chosen_start, end)


# ---------------------------------------------------------------------------
# Small helpers for safe math
# ---------------------------------------------------------------------------
def _pct(part: float | None, whole: float | None) -> float | None:
    """part / whole * 100, or None when it cannot be calculated."""
    if part is None or not whole:
        return None
    return round(part / whole * 100, 2)


def _margin_pct(revenue: float | None, cost: float | None) -> float | None:
    """Gross margin % = (revenue - cost) / revenue * 100."""
    if revenue is None or cost is None or not revenue:
        return None
    return round((revenue - cost) / revenue * 100, 2)


def _change(new: float | None, old: float | None) -> float | None:
    """new - old, or None if one of them is missing."""
    if new is None or old is None:
        return None
    return round(new - old, 2)


# ---------------------------------------------------------------------------
# Segment comparison (used by the compare_segments tool)
# ---------------------------------------------------------------------------
@dataclass
class SegmentComparison:
    """The result of compare_segments()."""

    dimension: str
    periods: Periods
    territory_filter: str | None
    rows: list[dict]  # one dict per segment, sorted by margin change
    total: dict  # the same numbers for everything together


def _row_numbers(segment: str, values: dict) -> dict:
    """Turn raw sums into the numbers people care about."""
    prev_margin = _margin_pct(values["prev_revenue"], values["prev_cost"])
    last_margin = _margin_pct(values["last_revenue"], values["last_cost"])
    prev_disc = _pct(values["prev_discount"], values["prev_gross"])
    last_disc = _pct(values["last_discount"], values["last_gross"])
    return {
        "segment": segment,
        "prev_revenue": round(values["prev_revenue"] or 0),
        "last_revenue": round(values["last_revenue"] or 0),
        "prev_margin_pct": prev_margin,
        "last_margin_pct": last_margin,
        "margin_change_pts": _change(last_margin, prev_margin),
        "prev_discount_pct": prev_disc,
        "last_discount_pct": last_disc,
        "discount_change_pts": _change(last_disc, prev_disc),
    }


def compare_segments(
    dimension: str,
    territory: str | None = None,
    today: date | None = None,
    month: str | None = None,
) -> SegmentComparison:
    """Compare one month with the month before, per segment.

    Args:
        dimension: "territory", "customer", "product" or "category"
        territory: optional filter, e.g. "Southwest" to drill down inside one territory
        today:     only used by tests to fix the date
        month:     optional "YYYY-MM". If empty, the last full month is used.

    Returns segments sorted by MARGIN CHANGE (biggest drop first).
    Sorting by margin change - not by profit in money - is the key detail:
    the agent once missed the real cause because it sorted by profit.
    """
    if dimension not in DIMENSIONS:
        allowed = ", ".join(DIMENSIONS)
        raise ValueError(f"Unknown dimension '{dimension}'. Use one of: {allowed}")

    periods = periods_for_month(month, today) if month else get_periods(today)
    column = DIMENSIONS[dimension]  # safe: comes from our whitelist

    # For each measure we build two sums: one for the previous month and
    # one for the last month. "CASE WHEN ... THEN ... END" means
    # "only count this line if it belongs to that month".
    def sums(name: str, expression: str) -> str:
        return (
            f"SUM(CASE WHEN o.order_date < ? THEN {expression} END) AS prev_{name}, "
            f"SUM(CASE WHEN o.order_date >= ? THEN {expression} END) AS last_{name}"
        )

    measures = [
        ("revenue", REVENUE_SQL),
        ("cost", COST_SQL),
        ("gross", GROSS_SALES_SQL),
        ("discount", DISCOUNT_SQL),
    ]
    select_parts = ", ".join(sums(name, expr) for name, expr in measures)

    sql = f"""
        SELECT {column} AS segment, {select_parts}
        {BASE_JOIN}
        WHERE o.order_date >= ? AND o.order_date < ?
    """
    # Each sums() pair needs two dates: the split point (last_start) twice.
    params: list = [periods.last_start, periods.last_start] * len(measures)
    params += [periods.previous_start, periods.this_month_start]

    if territory:
        sql += " AND c.territory = ?"  # "?" = safe placeholder for the value
        params.append(territory)

    # Query once per segment, and once more with no grouping for the total.
    headers, rows = fetch(sql + " GROUP BY 1", params)
    total_sql = sql.replace(f"SELECT {column} AS segment,", "SELECT 'TOTAL' AS segment,")
    total_headers, total_rows = fetch(total_sql, params)

    def as_dict(head: list[str], row: tuple) -> dict:
        values = dict(zip(head, row, strict=True))
        return {
            key: (float(v) if v is not None and key != "segment" else v)
            for key, v in values.items()
        }

    segment_rows = [_row_numbers(r[0], as_dict(headers, r)) for r in rows]
    total = _row_numbers("TOTAL", as_dict(total_headers, total_rows[0]))

    # Sort: biggest margin DROP first. Segments without a change go last.
    segment_rows.sort(key=lambda r: (r["margin_change_pts"] is None, r["margin_change_pts"] or 0))
    return SegmentComparison(dimension, periods, territory, segment_rows, total)


def comparison_to_text(result: SegmentComparison) -> str:
    """Format a SegmentComparison as a short text table for the AI."""
    scope = f" inside territory '{result.territory_filter}'" if result.territory_filter else ""
    header = (
        f"Comparison by {result.dimension}{scope}: "
        f"{result.periods.previous_label} (prev) vs {result.periods.last_label} (last).\n"
        "Sorted by margin change, biggest drop first. Percentages are in %, changes in points.\n"
    )
    columns = [
        "segment",
        "prev_revenue",
        "last_revenue",
        "prev_margin_pct",
        "last_margin_pct",
        "margin_change_pts",
        "prev_discount_pct",
        "last_discount_pct",
        "discount_change_pts",
    ]

    def line(row: dict) -> str:
        return " | ".join("n/a" if row[c] is None else str(row[c]) for c in columns)

    body = [" | ".join(columns)] + [line(r) for r in result.rows] + [line(result.total)]
    hint = (
        "\nTip: a segment explains the change when its margin fell much more than "
        "the TOTAL. Drill down with the territory filter to check customers or products."
    )
    return header + "\n".join(body) + hint


# ---------------------------------------------------------------------------
# Numbers for the pages (no AI involved)
# ---------------------------------------------------------------------------
def latest_order_date() -> date | None:
    """The date of the most recent order, or None if there is no data yet.

    Shown on the Ask page, so users know how up to date the numbers are.
    """
    try:
        _, rows = fetch("SELECT MAX(order_date) FROM orders")
    except DatabaseMissingError:
        return None
    return rows[0][0]


def margin_bridge(result: SegmentComparison) -> list[dict]:
    """Split the change in total gross margin into one effect per segment, plus sales mix.

    Total margin = sum over segments of (share of revenue x segment margin). So:
        change = sum( last_share x (last_margin - prev_margin) )     <- each segment's
                                                                         MARGIN effect
               + sum( (last_share - prev_share) x prev_margin )      <- the SALES MIX effect
    The parts add up EXACTLY to the total change (up to rounding). Used by the
    "margin bridge" chart on the Data overview page.
    """
    prev_total = result.total["prev_revenue"] or 1
    last_total = result.total["last_revenue"] or 1
    effects = []
    mix = 0.0
    for row in result.rows:
        prev_share = (row["prev_revenue"] or 0) / prev_total
        last_share = (row["last_revenue"] or 0) / last_total
        prev_margin = row["prev_margin_pct"] or 0
        last_margin = row["last_margin_pct"] or 0
        effects.append(
            {"segment": row["segment"], "effect_pts": last_share * (last_margin - prev_margin)}
        )
        mix += (last_share - prev_share) * prev_margin
    effects.sort(key=lambda e: e["effect_pts"])  # the biggest drop first
    effects.append({"segment": "Sales mix", "effect_pts": mix})
    return [{"segment": e["segment"], "effect_pts": round(e["effect_pts"], 3)} for e in effects]


def monthly_kpis() -> pd.DataFrame:
    """Revenue, gross margin %, discount rate, orders and average order value per month."""
    sql = f"""
        SELECT
            DATE_TRUNC('month', o.order_date)::DATE AS month_start,
            ROUND(SUM({REVENUE_SQL}), 0) AS revenue,
            ROUND((SUM({REVENUE_SQL}) - SUM({COST_SQL})) / SUM({REVENUE_SQL}) * 100, 2)
                AS gross_margin_pct,
            ROUND(SUM({DISCOUNT_SQL}) / SUM({GROSS_SALES_SQL}) * 100, 2) AS discount_rate_pct,
            COUNT(DISTINCT o.order_id) AS orders,
            ROUND(SUM({REVENUE_SQL}) / COUNT(DISTINCT o.order_id), 2) AS avg_order_value
        {BASE_JOIN}
        GROUP BY 1
        ORDER BY 1
    """
    return query_df(sql)


def table_overview() -> pd.DataFrame:
    """Every table with its number of rows."""
    from app.database import list_table_names  # local import keeps the top tidy

    rows = []
    for name in list_table_names():
        _, count = fetch(f"SELECT COUNT(*) FROM {name}")  # name comes from the database itself
        rows.append({"table": name, "rows": count[0][0]})
    return pd.DataFrame(rows)
