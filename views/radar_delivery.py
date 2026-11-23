# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
views/radar_delivery.py - Delivery performance: OTIF, schedule compliance (CTS) and volume compliance (VC).

THE PAGE READS TOP TO BOTTOM AS THE QUESTIONS A MANAGER ASKS
    How are we doing?                    four tiles: OTIF, on time, in full, number of lines (with the target and the change)
    Is it getting better or worse?       the trend by month
    Who is worst? Why do lines miss?     bars per vendor or customer, the reasons, how late
    When did it go wrong, and for whom?  the heat map
    What changed?                        the bridge: exact points per vendor or customer
    Which lines were worst?              a table with document numbers

PLAIN CODE, NO AI: every number comes from radar/delivery.py. The agent reaches the same numbers through three tools.
"""

from datetime import date
from pathlib import Path

import pandas as pd
import streamlit as st

from radar import charts, config, delivery, desk
from radar import page as radar_page
from radar import ui as radar_ui

user, ctx = radar_page.start(
    "Delivery Performance",
    "On time, in full, and why it changed. One calculation for suppliers (purchase orders) and customers (sales orders).",
)

sides = []  # which tabs this department may see (the same rule as the agent tools)
if ctx.department in ("Purchasing", "Logistics", "All"):
    sides.append(delivery.SUPPLIER)
if ctx.department in ("Logistics", "All"):
    sides.append(delivery.CUSTOMER)
if not sides:
    st.info("Delivery performance is for the Purchasing and Logistics departments and admins.")
    st.stop()

DB_PATH = str(config.EBIKE_DB_PATH)


@st.cache_data(show_spinner=False)
def cached_lines(
    db_path: str,
    changed: int,
    side: str,
    as_of: str,
    early: int,
    late: int,
    low: float,
    high: float,
    target: float,
) -> pd.DataFrame:
    """The lines of one side. `changed` (the file's change time) makes the cache forget old data when the database is rebuilt."""
    return delivery.lines_for(
        desk.get_tables(db_path), side, as_of, delivery.Definition(early, late, low, high, target)
    )


# ---------------------------------------------------------------------------
# The controls: the definition is ALWAYS visible, because OTIF depends heavily on the delivery window
# ---------------------------------------------------------------------------
st.caption(f"Data: {Path(DB_PATH).name} (made-up practice factory)")
with st.expander("Period, delivery window and target", expanded=False):
    c1, c2, c3 = st.columns(3)
    as_of = c1.date_input(
        "Looking from (today in the practice factory)",
        value=pd.Timestamp(config.SIM_TODAY).date(),
        min_value=date(2025, 10, 2),
        max_value=date(2026, 9, 30),
        key="dlv_asof",
    )
    days = c2.selectbox(
        "Compare the last N days with the N days before",
        [30, 60, 90, 180, 365],
        index=2,
        key="dlv_days",
    )
    target = c3.slider("OTIF target (%)", 50, 100, 95, key="dlv_target") / 100
    c4, c5, c6, c7 = st.columns(4)
    early = c4.number_input("Suppliers: days early still on time", 0, 14, 3, key="dlv_early")
    late = c5.number_input("Days late still on time", 0, 14, 1, key="dlv_late")
    low = c6.number_input("In full: from % of the order", 80, 100, 98, key="dlv_low") / 100
    high = c7.number_input("In full: up to % of the order", 100, 200, 110, key="dlv_high") / 100

definition = delivery.Definition(int(early), int(late), float(low), float(high), float(target))
before, after = delivery.default_periods(as_of, int(days))
changed = Path(DB_PATH).stat().st_mtime_ns if Path(DB_PATH).exists() else 0
tabs = st.tabs(
    [
        "Suppliers (purchase orders)" if s == delivery.SUPPLIER else "Customers (sales orders)"
        for s in sides
    ]
)


def draw(side: str) -> None:
    lines = cached_lines(
        DB_PATH,
        changed,
        side,
        str(as_of),
        definition.early_days,
        definition.late_days,
        definition.qty_low,
        definition.qty_high,
        definition.target,
    )
    now, previous = delivery.in_period(lines, *after), delivery.in_period(lines, *before)
    who = "vendor" if side == delivery.SUPPLIER else "customer"
    st.caption(f"Definition: {definition.describe(side)}.")
    if now.empty:
        st.info("There are no lines in this period. Choose a later date or a longer period.")
        return
    k, p = delivery.kpis(now), delivery.kpis(previous)

    def moved(key: str):
        return None if p[key] is None else (k[key] - p[key]) * 100

    prev_label = f"the {days} days before"
    radar_ui.delivery_tiles(
        [
            {
                "label": "OTIF (on time in full)",
                "rate": k["otif"],
                "target": definition.target,
                "change": moved("otif"),
                "previous_label": prev_label,
            },
            {
                "label": "On time (CTS)",
                "rate": k["cts"],
                "target": definition.target,
                "change": moved("cts"),
                "previous_label": prev_label,
            },
            {
                "label": "In full (VC)",
                "rate": k["vc"],
                "target": definition.target,
                "change": moved("vc"),
                "previous_label": prev_label,
            },
            {
                "label": "Lines",
                "value": k["lines"],
                "caption": f"{k['late_lines']} late"
                + (f", on average {k['avg_days_late']:.1f} days" if k["late_lines"] else "")
                + f" · {after[0]:%d %b} to {after[1]:%d %b %Y}",
            },
        ]
    )
    if k["vc"] == 1.0:
        st.caption(
            f"Every {'line' if side == delivery.SUPPLIER else 'order'} was in full, so OTIF and on time are the same number here."
        )

    names = dict(zip(lines["entity"], lines["entity_name"], strict=True))

    st.subheader("Is it getting better or worse?")
    st.altair_chart(
        charts.trend_chart(delivery.monthly(lines, rolling=3), definition.target), width="stretch"
    )
    st.caption(
        "Each month shows that month and the two before it (3-month rolling), so a few lines cannot swing the picture."
    )

    st.subheader("Who is worst? Why do lines miss?")
    left, right = st.columns(2)
    with left:
        st.markdown(f"**OTIF per {who}**, {after[0]:%d %b} to {after[1]:%d %b %Y}")
        st.altair_chart(
            charts.entity_chart(delivery.by_entity(now), definition.target, names), width="stretch"
        )
        st.caption("A pale bar means fewer than 10 lines: a hint, not a fact.")
    with right:
        st.markdown("**Why lines missed, by month**")
        if lines["otif"].all():
            st.info("No line missed.")
        else:
            st.altair_chart(charts.reasons_chart(lines), width="stretch")
        st.markdown("**How late?**")
        st.altair_chart(
            charts.lateness_chart(now, definition.early_days, definition.late_days, side),
            width="stretch",
        )

    st.subheader("When did it go wrong, and for whom?")
    st.altair_chart(
        charts.heatmap_chart(delivery.heatmap_data(lines), definition.target, names),
        width="stretch",
    )
    st.caption(
        "The number is the OTIF of that month. A faded cell has fewer than 3 lines and no number."
    )

    st.subheader("What changed?")
    options = {"OTIF": "otif", "On time (CTS)": "on_time", "In full (VC)": "in_full"}
    measure = options[
        st.radio("Explain the change in", list(options), horizontal=True, key=f"dlv_measure_{side}")
    ]
    try:
        result = delivery.bridge(lines, before, after, measure)
    except ValueError as error:
        st.info(str(error))
    else:
        left, right = st.columns([3, 2])
        with left:
            st.altair_chart(charts.bridge_chart(result.rows, names), width="stretch")
        with right:
            st.markdown(result.as_text(names).replace("$", "\\$"))
        st.caption(
            "Written by code, not by the AI: the parts add up to the total change. A pale bar could be chance. A solid bar is unlikely to be chance for that one vendor, but with about ten vendors compared an occasional false alarm is normal, so treat a bar as a lead to check, not as proof."
        )

    if side == delivery.SUPPLIER:
        notes = delivery.promise_gap(now, definition)
        if notes:
            st.info("**Fairness check.** " + " ".join(notes))

    st.subheader("Which lines were worst?")
    worst = delivery.worst_lines(now, 15)
    if worst.empty:
        st.success("No line missed in this period.")
    else:
        table = pd.DataFrame(
            {
                "Document": worst["document"],
                who.capitalize(): worst["entity"]
                + " "
                + worst["entity_name"].where(worst["entity_name"] != worst["entity"], ""),
                "Item": worst["item"],
                "Due": worst["promised_date"].dt.strftime("%Y-%m-%d"),
                "Received" if side == delivery.SUPPLIER else "Shipped": worst["actual_date"]
                .dt.strftime("%Y-%m-%d")
                .fillna("not yet"),
                "Days late": worst["days_late"],
                "Quantity": (worst["fill"] * 100).round(0).astype(int).astype(str) + "%",
                "Why it missed": worst["reason"],
            }
        )
        st.dataframe(table, hide_index=True, width="stretch")


for tab, side in zip(tabs, sides, strict=True):
    with tab:
        draw(side)
