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
    "late deliveries, a price jump, a scrap spike, stock below the safe level, or a planned lead time that is set far too short.\n"
    "- It finds the **likely cause** of an alert and shows the numbers behind it.\n"
    "- It can draft messages, such as an e-mail or a note on a vendor. **Nothing is sent until a person approves it.**"
)

st.subheader("Which page for what")
st.markdown(
    "| Page | Use it to | Who sees it |\n"
    "|---|---|---|\n"
    "| Alerts | See what needs attention, open one alert to see why, find its likely cause, and see whether something like it was seen before | Everyone |\n"
    "| Daily briefing | See where to look first today: what needs a decision now, what to watch this week, and what is clear | People with a department |\n"
    "| Ask the radar | Ask a question in plain words. Every answer shows its steps. You can rate an answer and open your earlier conversations again | People with a department |\n"
    "| Delivery performance | See how often orders arrive on time and in full, who is worst, and what changed | Purchasing, Logistics |\n"
    "| Purchasing desk | See overdue purchase orders, chase a vendor, read a vendor's scorecard and keep notes on a vendor | Purchasing |\n"
    "| Planning desk | See which stocks will run low, who depends on a vendor, which customers to warn, and what a vendor's delay would do | Logistics |\n"
    "| Production desk | See which batches look bad and which production orders are short of material | Production |\n"
    "| Upload a file | Load a purchase-order file: the AI proposes which column is which, and you check it before anything is loaded | Purchasing |\n"
    "| Approvals and audit | See what a person approved, how answers were rated, and a record of who did what | Managers, stewards, admins |\n"
    "| Admin | Manage people, the AI model, data and privacy | Admins |\n"
    "| How it works | This page | Everyone |"
)

st.subheader("Asking a question")
st.markdown(
    "- **The assistant** looks things up in the factory data and answers in plain words. It can draft an e-mail to a vendor or a note; "
    "it asks you before anything is sent or saved.\n"
    "- **The team of specialists** is a switch on the Ask page. A supervisor passes your question to a specialist for your department. "
    "The team only reads: it never sends or saves anything.\n"
    "- **While the assistant is working, the question box is locked.** It opens again when the answer is there.\n"
    "- **Rating an answer** changes nothing by itself. An admin reads the ratings and may write one short rule for the assistant."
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
