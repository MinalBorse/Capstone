# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
views/radar_production.py - Production desk: which batches look bad, and from which vendor (no AI needed).
"""

from datetime import date  # the replay end date

import pandas as pd  # tables for display
import streamlit as st  # the front-end library

from radar import config, desk, maintenance, plant_alerts, quality, readiness, safety
from radar import page as radar_page
from radar import ui as radar_ui

user, ctx = radar_page.start(
    "Production desk",
    "Which production batches look bad, and which vendor they came from. This shows where the scrap points to; it does not prove a cause.",
)

radar_page.require_department(
    ctx, ("Production", "All"), "The Production desk is for the Production department and admins."
)

tables = desk.get_tables(str(config.EBIKE_DB_PATH))
today = st.date_input(
    "Today in the practice factory",
    value=pd.Timestamp(config.SIM_TODAY).date(),
    min_value=date(2025, 10, 2),
    max_value=date(2026, 9, 30),
    key="desk_day",
)
as_of = pd.Timestamp(today)
plant_found = plant_alerts.run_plant_detectors(
    tables, as_of
)  # used by the line lamps and by the plant rules below

st.subheader("Which batches look bad?")
st.caption(
    f"A batch is suspect when at least {quality.MIN_ORDERS} finished production orders of the last {quality.WINDOW_DAYS} days used it and their scrap rate is {quality.MIN_SCRAP:.0%} or more. "
    "The vendor and material come from the purchase order of the batch."
)
suspect_batches = quality.suspects(tables, as_of)
batch_sentence = quality.quality_as_text(
    suspect_batches, as_of, quality.orders_checked(tables, as_of)
).split("\n")[0]
if suspect_batches:
    radar_ui.verdict(
        "act",
        "Batch looks bad" if len(suspect_batches) == 1 else "Batches look bad",
        batch_sentence,
        "Hold the batch until quality has checked it, and tell the buyer of that vendor.",
        number=len(suspect_batches),
    )
else:
    radar_ui.verdict("fine", "No batch looks bad", batch_sentence)
if suspect_batches:
    st.dataframe(quality.quality_frame(suspect_batches), hide_index=True, width="stretch")
    st.caption("This shows where the scrap points to. It does not prove the vendor caused it.")

st.subheader("Which orders are short of material?")
st.caption(
    f"The production orders planned to start in the next {readiness.HORIZON_DAYS} days. 'Short' means the stock on hand plus the purchase orders promised by the start, minus the usual use and what earlier orders reserve, is less than the order needs. "
    "'Watch' means a material it needs is already below its safety stock: it catches more late starts but is right less often. A warning, not a promise."
)
upcoming_orders = readiness.look_ahead(tables, as_of)
readiness_sentence = readiness.readiness_as_text(upcoming_orders, as_of).split("\n")[0]
short_orders = [r for r in upcoming_orders if r["tier"] == "short"]
watch_orders = [r for r in upcoming_orders if r["tier"] == "watch"]
if short_orders:
    radar_ui.verdict(
        "act",
        "Production order short of material"
        if len(short_orders) == 1
        else "Production orders short of material",
        readiness_sentence,
        "Find the missing material, or move the order, before it starts.",
        number=len(short_orders),
    )
elif watch_orders:
    radar_ui.verdict(
        "watch",
        "Production order to watch" if len(watch_orders) == 1 else "Production orders to watch",
        readiness_sentence,
        "Check the stock of the materials below their safety level before the order starts.",
        number=len(watch_orders),
    )
elif upcoming_orders:
    radar_ui.verdict(
        "fine",
        f"Material is ready for all {len(upcoming_orders)} orders that start soon",
        readiness_sentence,
    )
else:
    radar_ui.verdict(
        "info", "No production order starts soon", readiness_sentence, label="Nothing planned"
    )
if short_orders:  # the material flow of the first order that is short: where the flow breaks
    first = short_orders[0]
    material, missing = first["short_of"][0]
    st.markdown(
        radar_ui.flow_html(
            [
                {
                    "label": "Stock of",
                    "tag": material,
                    "status": f"Short by {missing:g}",
                    "tone": "bad",
                },
                {
                    "label": "Production order",
                    "tag": first["order_id"],
                    "status": f"Starts {first['planned_start']}",
                    "tone": "neutral",
                },
                {
                    "label": "Finished product",
                    "tag": first["product"],
                    "status": f"{first['pieces']} pieces",
                    "tone": "neutral",
                },
            ]
        ),
        unsafe_allow_html=True,
    )
    st.caption(
        "The red link shows where the flow breaks. This shows a shortage of stock, not a late delivery."
    )
if upcoming_orders:
    st.dataframe(
        readiness.readiness_frame(
            [r for r in upcoming_orders if r["tier"] != "ready"] or upcoming_orders
        ),
        hide_index=True,
        width="stretch",
    )

st.divider()
st.subheader("Machines and downtime (demonstration data)")
st.warning(
    "**Demonstration data.** The downtime below is invented for this project and is not connected to production: a breakdown does not delay an order here. "
    "It shows how such a view would look and be tested.",
    icon=":material/science:",
)
downtime = maintenance.downtime_summary(tables, as_of)
if downtime is None:
    st.info(
        "This dataset has no machine downtime data. Ask an admin to regenerate the practice data to get it."
    )
else:
    st.write(maintenance.downtime_as_text(downtime, as_of).split("\n")[0])
    spiking = {a.entity: a.severity for a in plant_found if a.alert_type == "BREAKDOWN_SPIKE"}
    lamp_words = {
        "urgent": ("bad", "Breaking down far more than usual"),
        "warn": ("warn", "Breaking down more than usual"),
    }
    st.markdown(
        radar_ui.lamps_html(
            [
                {
                    "label": f"Line {row['line']}",
                    "state": lamp_words.get(
                        spiking.get(row["line"]), ("ok", "No unusual downtime")
                    )[0],
                    "word": lamp_words.get(spiking.get(row["line"]), ("ok", "No unusual downtime"))[
                        1
                    ],
                }
                for row in downtime["lines"]
            ]
        ),
        unsafe_allow_html=True,
    )
    st.dataframe(maintenance.downtime_frame(downtime), hide_index=True, width="stretch")
    st.caption(
        "Scheduled time is 16 hours for every day a line had an order. Planned maintenance is known 28 days ahead; a breakdown is known when it happens. "
        "The orders touched are the ones planned on a line on a day of planned maintenance: they will have to move. This shows exposure, not delay."
    )

st.subheader("Safety (demonstration data, no personal data)")
st.warning(
    "**Demonstration data.** The inspections and near-misses below are invented and hold no personal data: only a plant, an area, a category, a severity and dates.",
    icon=":material/science:",
)
safety_now = safety.safety_summary(tables, as_of)
if safety_now is None:
    st.info(
        "This dataset has no safety data. Ask an admin to regenerate the practice data to get it."
    )
else:
    st.write(safety.safety_as_text(safety_now, as_of).replace("\n", "  \n"))
    if safety_now["overdue"]:
        st.dataframe(safety.safety_frame(safety_now), hide_index=True, width="stretch")

st.subheader("Do the plant rules fire today? (demonstration data)")
st.write(plant_alerts.alerts_as_text(plant_found, as_of, tables).split("\n")[0])
if plant_found:
    st.dataframe(plant_alerts.alerts_frame(plant_found), hide_index=True, width="stretch")
st.caption(
    "Three rules: a line that broke down far more than usual, a safety inspection overdue by a week or more, and a cluster of near-misses in one area. They say where to look, not why."
)
