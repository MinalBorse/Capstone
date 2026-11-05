"""
views/overview.py - key numbers, charts and tables. NO AI on this page.

Why have a page without AI?
    Simple, fixed questions ("what was revenue last month?") do not need an
    agent. Plain SQL is faster, free and gives the same answer every time.
    Knowing when NOT to use an agent is part of good agent design.

THE CONCEPTS USED HERE
    Agent vs pipeline  -> this page is a PIPELINE: fixed steps, always the same
                          (the Ask page is the AGENT)                  (Sprint 3, Part 1)
    Shared, tested maths -> it uses analytics.py, the same code as the
                          agent's compare_segments tool
    Caching            -> @st.cache_data(ttl=300): the same queries are not
                          re-run on every click, for 5 minutes

A GOOD TEST (2026-11-04)
    With the Wi-Fi off, this page still works, while the Ask page cannot reach
    the AI: the pipeline needs no AI.
"""

import streamlit as st

from app import analytics
from app.database import DatabaseMissingError, database_exists
from app.ui.components import page_header

page_header(
    "Data overview",
    "Key numbers for last month, calculated directly from the database. "
    "No AI is used on this page.",
    eyebrow="Analyse",
)

# Stop early with a clear message if there is no data yet.
if not database_exists():
    st.error(
        "The database was not found. Create it with: uv run python data/seed_mini.py",
        icon=":material/error:",
    )
    st.stop()  # nothing below this line runs


# ---------------------------------------------------------------------------
# Cached data loading
# ---------------------------------------------------------------------------
# @st.cache_data remembers the result for 5 minutes (ttl = time to live),
# so clicking around the app does not re-run the same queries every time.
@st.cache_data(ttl=300)
def load_monthly():
    return analytics.monthly_kpis()


@st.cache_data(ttl=300)
def load_territories():
    result = analytics.compare_segments("territory")
    return result.rows, result.total, result.periods.last_label, result.periods.previous_label


@st.cache_data(ttl=300)
def load_tables():
    return analytics.table_overview()


try:
    monthly = load_monthly()
    territory_rows, total, last_label, previous_label = load_territories()
    tables = load_tables()
except DatabaseMissingError as error:
    st.error(str(error))
    st.stop()


# ---------------------------------------------------------------------------
# 1. Key numbers for last month (compared with the month before)
# ---------------------------------------------------------------------------
st.subheader(f"{last_label} compared with {previous_label}")


def delta(new, old, unit=""):
    """Text for the small change arrow under each number, or None."""
    if new is None or old is None:
        return None
    return f"{new - old:+.2f}{unit}"  # "+" sign always shown, 2 decimals


col1, col2, col3 = st.columns(3)
with col1:
    st.metric(
        "Revenue",
        f"{total['last_revenue']:,.0f}",
        delta=f"{total['last_revenue'] - total['prev_revenue']:+,.0f}",
        border=True,
    )
with col2:
    st.metric(
        "Gross margin",
        f"{total['last_margin_pct']}%",
        delta=delta(total["last_margin_pct"], total["prev_margin_pct"], " pts"),
        border=True,
    )
with col3:
    # More discount is BAD, so "inverse" shows an increase in red.
    st.metric(
        "Discount rate",
        f"{total['last_discount_pct']}%",
        delta=delta(total["last_discount_pct"], total["prev_discount_pct"], " pts"),
        delta_color="inverse",
        border=True,
    )


# ---------------------------------------------------------------------------
# 2. Trends over time
# ---------------------------------------------------------------------------
st.subheader("Monthly trend")
st.caption("The current month is still in progress, so its revenue is lower.")
left, right = st.columns(2)
with left:
    st.markdown("**Revenue**")
    st.line_chart(monthly, x="month_start", y="revenue", height=240)
with right:
    st.markdown("**Gross margin %**")
    st.line_chart(monthly, x="month_start", y="gross_margin_pct", height=240)


# ---------------------------------------------------------------------------
# 3. Territories, sorted by margin change (biggest drop first)
# ---------------------------------------------------------------------------
st.subheader("Territories by margin change")
st.caption(
    "A territory whose margin fell much more than the total is worth investigating. "
    "Ask the AI on the Ask page to explain why."
)

# Show friendly column names instead of the technical ones.
st.dataframe(
    territory_rows,
    hide_index=True,
    column_order=[
        "segment",
        "last_revenue",
        "prev_margin_pct",
        "last_margin_pct",
        "margin_change_pts",
        "prev_discount_pct",
        "last_discount_pct",
    ],
    column_config={
        "segment": "Territory",
        "last_revenue": st.column_config.NumberColumn(f"Revenue {last_label}", format="%d"),
        "prev_margin_pct": st.column_config.NumberColumn(
            f"Margin {previous_label}", format="%.2f%%"
        ),
        "last_margin_pct": st.column_config.NumberColumn(f"Margin {last_label}", format="%.2f%%"),
        "margin_change_pts": st.column_config.NumberColumn("Margin change (pts)", format="%+.2f"),
        "prev_discount_pct": st.column_config.NumberColumn(
            f"Discount {previous_label}", format="%.2f%%"
        ),
        "last_discount_pct": st.column_config.NumberColumn(
            f"Discount {last_label}", format="%.2f%%"
        ),
    },
)


# ---------------------------------------------------------------------------
# 4. What is in the database
# ---------------------------------------------------------------------------
with st.expander("Tables in the database"):
    st.dataframe(
        tables,
        hide_index=True,
        column_config={
            "table": "Table",
            "rows": st.column_config.NumberColumn("Rows", format="%d"),
        },
    )
