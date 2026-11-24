# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
views/radar_help.py - How it works: what each page is for, what the words mean, what the radar never does.

Everybody may read this page, also a person who has no department yet. The definition of "on time" and "in
full" is quoted from the code (radar/delivery.py), so this page can never disagree with the numbers.
"""

import streamlit as st

from radar import page as radar_page
from radar.delivery import CUSTOMER, SUPPLIER, Definition

radar_page.start(
    "How it works",
    "What each page is for, what the words mean, and what the radar never does.",
    need_data=False,
    need_department=False,
)

st.subheader("What the radar does")
st.markdown(
    "- It looks through the factory data every day and raises an **alert** when something looks wrong: "
    "late deliveries, a price jump, a scrap spike, stock below the safe level, or a missing lead time.\n"
    "- It finds the **likely cause** of an alert and shows the numbers behind it.\n"
    "- It can draft messages, such as an e-mail or a note on a vendor. **Nothing is sent until a person approves it.**"
)

st.subheader("Which page for what")
st.markdown(
    "| Page | Use it to | Who sees it |\n"
    "|---|---|---|\n"
    "| Alerts | See what needs attention and open one alert to see why | Everyone |\n"
    "| Ask the radar | Ask a question in plain words. Every answer shows its steps | People with a department |\n"
    "| Delivery performance | See how often orders arrive on time and in full | Purchasing, Logistics |\n"
    "| Purchasing desk | See overdue purchase orders and draft a message to chase a vendor | Purchasing |\n"
    "| Planning desk | See when a vendor's delay would make stock run short | Logistics |\n"
    "| Upload a file | Add a vendor or order file: the AI proposes how its columns match, you approve | Purchasing |\n"
    "| Approvals and audit | Approve or reject what the AI wants to do, and see who did what | Managers, stewards, admins |\n"
    "| Admin | Manage people, the AI model, data and privacy | Admins |"
)

st.subheader("Words used in the radar")
definition = Definition()
st.markdown(
    "- **On time and in full (OTIF)**: the share of orders that arrived on time *and* with the right quantity.\n"
    "- **On time** and **In full** show the two parts on their own. If OTIF is low, they show which part is the problem.\n"
    f"- **Suppliers:** {definition.describe(SUPPLIER)}.\n"
    f"- **Customers:** {definition.describe(CUSTOMER)}.\n"
    "- **What changed**: splits a change into each vendor's or customer's own performance and the shift in how much "
    "each one supplies or orders. The parts add up exactly to the total change.\n"
    "- **Likely real** and **Could be chance**: a small change can be normal ups and downs. "
    '"Could be chance" means the radar can\'t tell it apart from that.'
)

st.subheader("What the radar never does")
st.markdown(
    "- It never sends anything without a person's approval.\n"
    "- It only reads the factory data. It cannot change it.\n"
    "- People see only their own department's data, and the system checks this again on every request.\n"
    "- Personal data in a typed question, such as an e-mail address or a phone number, is hidden before the AI sees it.\n"
    "- Its answers can still be wrong. Open **the steps behind an answer** to check the numbers."
)
