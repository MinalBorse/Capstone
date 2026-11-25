# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
views/radar_production.py - Production desk: which batches look bad, and from which vendor (no AI needed).
"""

from datetime import date  # the replay end date

import pandas as pd  # tables for display
import streamlit as st  # the front-end library

from radar import config, desk, quality, readiness
from radar import page as radar_page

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

st.subheader("Which batches look bad?")
st.caption(
    f"A batch is suspect when at least {quality.MIN_ORDERS} finished production orders of the last {quality.WINDOW_DAYS} days used it and their scrap rate is {quality.MIN_SCRAP:.0%} or more. "
    "The vendor and material come from the purchase order of the batch."
)
suspect_batches = quality.suspects(tables, as_of)
st.write(
    quality.quality_as_text(suspect_batches, as_of, quality.orders_checked(tables, as_of)).split(
        "\n"
    )[0]
)
if suspect_batches:
    st.dataframe(quality.quality_frame(suspect_batches), hide_index=True, width="stretch")
    st.caption("This shows where the scrap points to. It does not prove the vendor caused it.")

st.subheader("Which orders are short of material?")
st.caption(
    f"The production orders planned to start in the next {readiness.HORIZON_DAYS} days. 'Short' means the stock on hand plus the purchase orders promised by the start, minus the usual use and what earlier orders reserve, is less than the order needs. "
    "'Watch' means a material it needs is already below its safety stock: it catches more late starts but is right less often. A warning, not a promise."
)
upcoming_orders = readiness.look_ahead(tables, as_of)
st.write(readiness.readiness_as_text(upcoming_orders, as_of).split("\n")[0])
if upcoming_orders:
    st.dataframe(
        readiness.readiness_frame(
            [r for r in upcoming_orders if r["tier"] != "ready"] or upcoming_orders
        ),
        hide_index=True,
        width="stretch",
    )
