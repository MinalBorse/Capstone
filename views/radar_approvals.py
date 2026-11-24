# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
views/radar_approvals.py - Approvals and audit: the emails sent, the feedback on answers and the audit log.
"""

import pandas as pd  # tables for display
import streamlit as st  # the front-end library

from radar import page as radar_page
from radar import store

user, ctx = radar_page.start(
    "Approvals and audit",
    "Everything the AI wanted to do that needed a person, and a record of everything that happened.",
)

if ctx.role in ("steward", "admin", "manager"):
    st.subheader("Emails sent (a dry run unless SMTP is configured)")
    st.dataframe(pd.DataFrame(store.list_outbox()), hide_index=True, width="stretch")
if ctx.role in ("steward", "admin", "manager"):
    summary = store.feedback_summary()
    st.subheader("Feedback on answers")
    st.write(f"Helpful: {summary['up']}   Not helpful: {summary['down']}")
    if summary["up"] + summary["down"]:
        st.dataframe(
            pd.DataFrame(store.list_feedback())[
                ["created", "user_id", "rating", "question", "comment"]
            ],
            hide_index=True,
            width="stretch",
        )
if ctx.role == "admin":
    st.subheader("Audit log")
    st.dataframe(pd.DataFrame(store.audit_events()), hide_index=True, width="stretch")
if ctx.role == "analyst":
    st.info("Outbox and audit log are for managers, stewards and admins.")
