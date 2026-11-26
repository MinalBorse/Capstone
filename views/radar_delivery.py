# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
views/radar_delivery.py - Delivery performance: how often orders arrive on time and in full, and why it changed.

THE PAGE READS TOP TO BOTTOM AS THE QUESTIONS A MANAGER ASKS (the first screen answers the first four)
    How are we doing?                    four tiles: on time and in full, on time, in full, number of lines
    Is it getting better or worse?       the trend by month
    Who is worst?                        bars per vendor or customer
    What changed?                        the exact points per vendor or customer
    Which lines were worst?              a table with document numbers
    More analysis (folded away)          why lines missed, how late, and when it went wrong (the heat map)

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
    "Delivery performance",
    "How often orders arrive on time and in full, and why it changed. Suppliers (purchase orders) and customers (sales orders).",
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
# The controls: the definition is ALWAYS visible, because the result depends heavily on the delivery window
# ---------------------------------------------------------------------------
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
    target = (
        c3.slider(
            "Target for on time and in full (%)",
            50,
            100,
            95,
            key="dlv_target",
            help="The share of lines that should arrive on time and in full.",
        )
        / 100
    )
    c4, c5, c6, c7 = st.columns(4)
    early = c4.number_input(
        "Suppliers: days early still on time",
        0,
        14,
        3,
        key="dlv_early",
        help="Arriving this many days before the promised date still counts as on time.",
    )
    late = c5.number_input(
        "Days late still on time",
        0,
        14,
        1,
        key="dlv_late",
        help="Arriving this many days after the promised date still counts as on time.",
    )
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
                "label": "On time and in full",
                "help": "The share of lines that arrived on time and with the right quantity (also called OTIF).",
                "rate": k["otif"],
                "target": definition.target,
                "change": moved("otif"),
                "previous_label": prev_label,
            },
            {
                "label": "On time",
                "help": "The share of lines that arrived inside the allowed delivery window.",
                "rate": k["cts"],
                "target": definition.target,
                "show_target": False,
                "change": moved("cts"),
                "previous_label": prev_label,
            },
            {
                "label": "In full",
                "help": "The share of lines that arrived with the right quantity.",
                "rate": k["vc"],
                "target": definition.target,
                "show_target": False,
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
            f'Every {"line" if side == delivery.SUPPLIER else "order"} was in full, so "on time and in full" and "on time" are the same number here.'
        )

    names = dict(zip(lines["entity"], lines["entity_name"], strict=True))

    st.subheader("Is it getting better or worse? (3-month average)")
    st.altair_chart(
        charts.trend_chart(delivery.monthly(lines, rolling=3), definition.target), width="stretch"
    )

    st.subheader("Who is worst?")
    st.markdown(f"**On time and in full per {who}**, {after[0]:%d %b} to {after[1]:%d %b %Y}")
    st.altair_chart(
        charts.entity_chart(delivery.by_entity(now), definition.target, names), width="stretch"
    )
    st.caption("A pale bar means fewer than 10 lines: a hint, not a fact.")

    st.subheader("What changed?")
    options = {"On time and in full": "otif", "On time": "on_time", "In full": "in_full"}
    measure = options[
        st.radio("Explain the change in", list(options), horizontal=True, key=f"dlv_measure_{side}")
    ]
    try:
        result = delivery.bridge(lines, before, after, measure)
    except ValueError as error:
        st.info(str(error), icon=":material/info:")
    else:
        word = delivery.MEASURE_WORDS.get(measure, "On time and in full")
        change = result.change_points
        arrow = "▲" if change > 0 else "▼" if change < 0 else "–"
        radar_ui.kpi_tiles(
            [
                {
                    "label": f"Before · {result.before[0]:%d %b} to {result.before[1]:%d %b %Y}",
                    "value": f"{result.otif_before:.1%}",
                    "caption": f"{result.lines_before} lines",
                },
                {
                    "label": f"After · {result.after[0]:%d %b} to {result.after[1]:%d %b %Y}",
                    "value": f"{result.otif_after:.1%}",
                    "caption": f"{result.lines_after} lines",
                },
                {
                    "label": f"Change in {word[0].lower() + word[1:]}",
                    "value": f"{arrow} {change:+.1f} points",
                    "caption": "better" if change > 0 else "worse" if change < 0 else "no change",
                    "tone": "good" if change > 0 else "urgent" if change < 0 else "",
                },
            ]
        )
        unsure = int((result.rows["signal"] == "within noise").sum())
        if unsure:
            st.warning(
                f"{unsure} of the {len(result.rows)} changes below could be chance: few lines, or within the usual swing. They are drawn pale and marked. Treat them as leads to check, not as facts.",
                icon=":material/warning:",
            )
        else:
            st.success(
                "Every change below is larger than the usual swing.", icon=":material/check_circle:"
            )
        st.altair_chart(charts.bridge_chart(result.rows, names), width="stretch")
        table = radar_ui.change_table(result.rows, names, who.capitalize())
        st.dataframe(
            table,
            hide_index=True,
            width="stretch",
            column_config={
                "Trend": st.column_config.TextColumn(width="small"),
                "Change": st.column_config.NumberColumn(
                    format="%+.1f",
                    width="small",
                    help="How much this one moved the total, in percentage points. The rows add up to the total change.",
                ),
                "Own": st.column_config.NumberColumn(
                    format="%+.1f",
                    width="small",
                    help="The part that comes from this one delivering better or worse than before.",
                ),
                "Share": st.column_config.NumberColumn(
                    format="%+.1f",
                    width="small",
                    help="The part that comes from this one having more or fewer lines than before.",
                ),
                "Before": st.column_config.NumberColumn(format="%.0f%%", width="small"),
                "After": st.column_config.NumberColumn(format="%.0f%%", width="small"),
                "Lines": st.column_config.TextColumn(width="small"),
                "Reading": st.column_config.TextColumn(
                    width="medium",
                    help="'Could be chance' means few lines, or a change within the usual swing.",
                ),
            },
        )
        st.caption(
            "**Change = Own + Share**, in percentage points. Own: it delivered better or worse than before. Share: it had more or fewer lines than before."
        )
        st.download_button(
            "Download this table",
            data=table.to_csv(index=False),
            file_name=f"what_changed_{side}_{measure}.csv",
            mime="text/csv",
            icon=":material/download:",
            key=f"dlv_download_{side}",
        )
        with st.expander("How to read this", icon=":material/info:"):
            st.markdown(
                "- **One bar per "
                + who
                + "**, the worst at the top. The number is how much it moved the total, in percentage points; a minus is worse.\n"
                "- **Red** is worse and **green** is better, when the change is likely real. A **pale grey** bar could be chance: do not chase it yet.\n"
                "- The table splits each change into its **own performance** (it delivered better or worse) and its **share of lines** (it had more or fewer lines).\n"
                "- Hover over a bar for the numbers behind it. The rows add up to the total change."
            )
        with st.expander("The same in words", icon=":material/notes:"):
            st.markdown(result.as_text(names).replace("$", "\\$"))
        st.caption(
            "Calculated by code, not by the AI, so the parts add up to the total change. "
            f"Treat any bar as a lead to check, not as proof, because with many {who}s an occasional false alarm is normal."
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

    with st.expander("More analysis: why lines missed, how late, and when it went wrong"):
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
        st.markdown(f"**When did it go wrong, and for which {who}?**")
        st.altair_chart(
            charts.heatmap_chart(delivery.heatmap_data(lines), definition.target, names),
            width="stretch",
        )
        st.caption(
            "The number is the share on time and in full in that month. A faded cell has fewer than 3 lines and no number."
        )


for tab, side in zip(tabs, sides, strict=True):
    with tab:
        draw(side)
