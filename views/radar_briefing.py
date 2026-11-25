# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
views/radar_briefing.py - Daily briefing: what does my department need to know this morning? (no AI needed).
"""

from datetime import date  # the replay end date

import pandas as pd  # tables for display
import streamlit as st  # the front-end library

from radar import briefing, config, desk
from radar import page as radar_page

user, ctx = radar_page.start(
    "Daily briefing",
    "Where to look first today, for your department. Every number comes from a page you can open; the briefing decides nothing.",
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

items = briefing.build(tables, as_of, ctx.department)
st.text(briefing.briefing_as_text(items, as_of, ctx.department))
st.dataframe(briefing.briefing_frame(items), hide_index=True, width="stretch")
