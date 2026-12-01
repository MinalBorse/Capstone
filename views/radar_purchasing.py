# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
views/radar_purchasing.py - Purchasing desk: overdue orders, chase emails, vendor scorecard and notes (no AI needed).
"""

from datetime import date  # the replay end date

import pandas as pd  # tables for display
import streamlit as st  # the front-end library

from radar import config, desk, impact, purchasing, store, vendor_risk
from radar import page as radar_page
from radar import ui as radar_ui
from radar.departments import ROLES_THAT_CAN_REQUEST_EMAIL

user, ctx = radar_page.start(
    "Purchasing desk",
    "Chase late orders and prepare for vendor meetings. The text of every email is written by the system, never by the AI.",
)

radar_page.require_department(
    ctx, ("Purchasing", "All"), "The Purchasing desk is for the Purchasing department and admins."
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

late = purchasing.find_overdue(tables, as_of)
if late.empty:
    st.info("No purchase order is more than 3 days past its promised date on this day.")
else:
    summary = purchasing.overdue_by_vendor(late)
    st.write(
        purchasing.overdue_sentence(summary)
    )  # the same facts as text: the table below is a picture to a screen reader
    st.dataframe(pd.DataFrame(summary), hide_index=True, width="stretch")
    vendor = st.selectbox(
        "Write a chase email for",
        [v["vendor_id"] for v in summary],
        key="desk_chase_vendor",
    )
    draft = purchasing.draft_chase_email(tables, vendor, as_of)
    st.text_input("To (chosen by code, not by the AI)", draft["recipient"], disabled=True)
    st.text_input("Subject", draft["subject"], disabled=True)
    st.text_area("Body (written by code)", draft["body"], height=260, disabled=True)
    if ctx.role in ROLES_THAT_CAN_REQUEST_EMAIL:
        if st.button("Approve and send this chase email", type="primary"):
            store.save_chase_draft(draft)
            store.set_chase_status(draft["draft_id"], "approved")  # your click IS the approval
            store.log_event(user.user_id, "chase email approved", draft["draft_id"])
            message = desk.send_chase_email_impl(ctx, draft["draft_id"])
            if message.startswith("ERROR"):
                st.error(radar_ui.plain_message(message))
            else:
                st.success(message)
    else:
        st.caption("Only data stewards and admins may send chase emails.")
st.markdown("#### Which vendors need attention first?")
_ranking = vendor_risk.rank_vendors(tables, as_of)
st.text(vendor_risk.ranking_as_text(_ranking, as_of, 3))
st.dataframe(vendor_risk.ranking_frame(_ranking), hide_index=True, width="stretch")
st.markdown("#### Vendor scorecard")
card_vendor = st.selectbox("Vendor", sorted(tables["vendors"]["vendor_id"]), key="desk_card_vendor")
st.text(desk.get_vendor_scorecard_impl(ctx, card_vendor, f"{as_of:%Y-%m-%d}"))
new_note = st.text_input(
    "Add a short note about this vendor (no personal data)",
    key="desk_note",
    max_chars=desk.MAX_NOTE_CHARS,
)
if st.button("Save note") and new_note:
    message = desk.add_vendor_note_impl(
        ctx, card_vendor, new_note
    )  # screened for hidden instructions and personal data
    # A line that is only an expression is shown on the page: "st.rerun() if ... else None" put the word None under a refused
    # note (seen by the author on 2026-12-01).
    if message.startswith("ERROR"):
        st.error(radar_ui.plain_message(message))
    else:
        st.rerun()
for note in store.list_vendor_notes(card_vendor):
    st.write(f"#{note['id']} ({note['created'][:10]}, {note['author']}): {note['note']}")
    if st.button("Forget this note", key=f"forget_note_{note['id']}"):
        store.forget_vendor_note(note["id"])
        st.rerun()
st.markdown("#### Which products depend on this vendor?")
st.text(
    impact.impact_as_text(
        impact.impact_of_vendor(tables, as_of, card_vendor, with_runout=False), "product", 10
    )
)
