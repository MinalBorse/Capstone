# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
views/radar_briefing.py - Daily briefing: what does my department need to know this morning? (no AI needed),
and for managers a weekly summary in words (since 2026-12-02: code works out what changed, the AI writes, code checks the numbers).
"""

from datetime import date  # the replay end date

import pandas as pd  # tables for display
import streamlit as st  # the front-end library

from radar import briefing, config, desk, store, writeups
from radar import page as radar_page
from radar import ui as radar_ui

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

PAGE_FILES = {
    "Purchasing desk": "views/radar_purchasing.py",
    "Production desk": "views/radar_production.py",
    "Planning desk": "views/radar_planning.py",
    "Ask the radar": "views/radar_ask.py",
}


def link_to(name: str) -> None:
    """A link to the page where the next step is done."""
    if not name:
        return
    try:
        st.page_link(PAGE_FILES[name], label=f"Open: {name}", icon=":material/arrow_forward:")
    except Exception:  # noqa: BLE001  the page is not in this person's menu (or this page runs alone in a test): name the page instead
        st.caption(f"Where: {name}, in the menu on the left.")


items = briefing.build(tables, as_of, ctx.department)
cards = briefing.cards(items, ctx.department)
who = "all departments" if ctx.department == "All" else ctx.department
st.subheader(f"Daily briefing for {who} on {as_of:%Y-%m-%d}")

count = {
    level: sum(1 for card in cards if card["level"] == level) for level in briefing.LEVEL_ORDER
}
radar_ui.kpi_tiles(
    [
        {
            "label": "Act today",
            "value": count["act"],
            "caption": "something is already wrong, or a person is waiting",
            "tone": "urgent" if count["act"] else "",
        },
        {"label": "Watch this week", "value": count["watch"], "caption": "a forecast or a ranking"},
        {
            "label": "Nothing to do",
            "value": count["fine"],
            "caption": "checked, and clear",
            "tone": "good" if count["fine"] else "",
        },
    ]
)
if count["act"]:
    st.warning(
        f"{count['act']} of the {len(cards)} lines need a decision today. They come first below, each with its next step.",
        icon=":material/warning:",
    )
else:
    st.success("Nothing needs a decision today.", icon=":material/check_circle:")

for level in briefing.LEVEL_ORDER:
    group = [card for card in cards if card["level"] == level]
    if not group:
        continue
    st.markdown(f"#### {briefing.LEVEL_WORDS[level]}")
    for card in group:
        st.markdown(radar_ui.briefing_card_html(card), unsafe_allow_html=True)
        if level != "fine":
            link_to(card["page"])

with st.expander("The same in words (what the assistant reads)", icon=":material/notes:"):
    st.text(briefing.briefing_as_text(items, as_of, ctx.department))
with st.expander("As a table", icon=":material/table_rows:"):
    st.dataframe(briefing.briefing_frame(items), hide_index=True, width="stretch")
# ---- this week in words, for a manager (added 2026-12-02): code works out what changed, the AI writes, code checks every number
if ctx.role in ("manager", "admin"):
    st.markdown("#### This week, in words")
    st.caption(
        "For managers: the AI writes what got worse, what got better, what is new and what still waits, from this briefing a week ago "
        "and today and from the alerts. Code checks every number in it."
    )
    week_key = (ctx.department, f"{as_of:%Y-%m-%d}")
    if st.button("Write this week's summary", key="weekly_summary"):
        week = writeups.week_facts(
            tables,
            as_of,
            ctx.department,
            store.list_alerts(None if ctx.department == "All" else ctx.department),
        )
        with st.spinner("Writing the summary..."):
            st.session_state["weekly_summary_result"] = (
                week_key,
                writeups.for_person(ctx, week, writeups.model_or_none()),
                week,
            )
    saved_week = st.session_state.get("weekly_summary_result")
    if saved_week and saved_week[0] == week_key:
        writeups.show(st, saved_week[1], saved_week[2])

st.caption(
    "The levels are fixed rules, not a judgement of the AI: 'Act today' when something has already gone wrong or a person is waiting; "
    "'Watch this week' when it is a forecast or a ranking. A briefing tells you where to look first; it decides nothing."
)
