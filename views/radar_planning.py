# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
views/radar_planning.py - Planning desk: what if a vendor is late? (a calculator, not a forecast).
"""

from datetime import date  # the replay end date

import pandas as pd  # tables for display
import streamlit as st  # the front-end library

from radar import config, desk, runout, whatif
from radar import page as radar_page

user, ctx = radar_page.start(
    "Planning desk",
    "Ask what happens to stock if a vendor delivers late. This is a calculator for the open orders, not a forecast.",
)

radar_page.require_department(
    ctx, ("Logistics", "All"), "The Planning desk is for the Logistics department and admins."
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

st.subheader("Which stocks will run low?")
st.caption(
    "A projection from the stock, the recent use, the open orders and the usual ordering rhythm. 'Likely' means the projected stock goes below its "
    "safety stock; 'possible' means it could if things go a bit worse. It is a projection, not a promise."
)
runout_rows = runout.runout_rows(tables, as_of)
st.write(runout.summary_sentence(runout_rows))
if runout_rows:
    st.dataframe(
        pd.DataFrame(runout_rows)[
            [
                "material_id",
                "plant_id",
                "status",
                "stock_now",
                "safety_stock",
                "daily_usage",
                "days_of_cover",
                "open_orders",
                "warning_date",
                "possible_day",
            ]
        ],
        hide_index=True,
        width="stretch",
    )
st.subheader("What if a vendor is late?")

st.caption(
    "Open orders only, no new orders: this asks 'what if nothing else changes?'. It is a calculator, not a forecast."
)
what_vendor = st.selectbox(
    "Vendor", sorted(tables["vendors"]["vendor_id"]), key="desk_whatif_vendor"
)
delay = st.slider("Days late", 1, 30, 7, key="desk_whatif_delay")
if st.button("Calculate", type="primary"):
    result = whatif.what_if_vendor_delay(tables, as_of, what_vendor, delay)
    if not result["rows"]:
        st.info("This vendor has no stock data to project.")
    else:
        st.write(
            f"{result['materials_hurt']} of {result['materials_checked']} materials get worse."
        )
        columns = [
            "material_id",
            "plant_id",
            "stock_now",
            "daily_usage",
            "baseline_stockout",
            "scenario_stockout",
            "baseline_lowest",
            "scenario_lowest",
            "safety_stock",
            "effect",
        ]
        st.dataframe(pd.DataFrame(result["rows"])[columns], hide_index=True, width="stretch")
