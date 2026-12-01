# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
views/radar_planning.py - Planning desk: what if a vendor is late? (a calculator, not a forecast).
"""

from datetime import date  # the replay end date

import pandas as pd  # tables for display
import streamlit as st  # the front-end library

from radar import (
    config,
    cost_of_delay,
    desk,
    impact,
    inventory,
    logistics_alerts,
    notice,
    runout,
    whatif,
)
from radar import page as radar_page
from radar import ui as radar_ui
from radar.departments import ROLES_THAT_CAN_SEE_COSTS

user, ctx = radar_page.start(
    "Planning desk",
    "Which stocks will run low, and what happens to stock if a vendor delivers late. Both come from the open orders and the recent use; they are calculations, not promises.",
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
    shown = runout.display_frame(runout_rows)
    st.dataframe(
        shown.style.map(runout.status_style, subset=["Status"]),
        hide_index=True,
        width="stretch",
        height=min(
            35 * (len(shown) + 1) + 3, 900
        ),  # tall enough to show every stock without a scroll bar inside the page
    )
st.subheader("Who depends on a vendor?")
st.caption(
    "From a vendor to the materials it supplies, the products that use them (through every level of the bill of materials), the open customer orders and the customers. "
    "It shows who depends on the vendor; it does not predict late deliveries."
)
trace_vendor = st.selectbox(
    "Vendor to trace", sorted(tables["vendors"]["vendor_id"]), key="desk_impact_vendor"
)
chain = impact.impact_of_vendor(tables, as_of, trace_vendor)
st.write(impact.impact_as_text(chain, "customer", 5).split("\n")[0])
if chain["products"]:
    st.dataframe(impact.product_frame(chain), hide_index=True, width="stretch")
    st.caption("The customers with the most open units behind this vendor")
    st.dataframe(
        radar_ui.with_urgency(impact.customer_frame(chain, 10), as_of),
        hide_index=True,
        width="stretch",
    )
st.subheader("Which customers should hear from us?")
st.caption(
    "Customers whose open orders are due on or after a LIKELY shortage of a material they depend on. The app never sends anything: it prepares an honest draft, "
    "and you read it, change it if you need to, and send it yourself."
)


@st.cache_data(show_spinner=False)
def watched_orders(_tables, day: str):
    """The watch list of one day, kept so that a click on a control does not work it out again."""
    return notice.watch_orders(_tables, pd.Timestamp(day))


watch = watched_orders(tables, f"{as_of:%Y-%m-%d}")
inform = notice.customers_to_inform(tables, watch)
notice_sentence = notice.customers_as_text(inform, as_of, 4)
if inform:
    notice_table = radar_ui.with_urgency(notice.customers_frame(inform), as_of)
    first = notice_table.iloc[0]
    radar_ui.verdict(
        "act",
        "Customer should hear from us" if len(inform) == 1 else "Customers should hear from us",
        notice_sentence,
        f"Start with {first['Customer']} ({first['Urgency'].lower()}): choose the customer below, read the draft and send it yourself. The app sends nothing.",
        number=len(inform),
    )
    st.dataframe(notice_table, hide_index=True, width="stretch")
else:
    radar_ui.verdict("fine", "No customer needs to hear from us today", notice_sentence)
if inform:
    notice_customer = st.selectbox(
        "Customer to write to", [c["customer_id"] for c in inform], key="desk_notice_customer"
    )
    draft = notice.draft_notice(tables, as_of, notice_customer, watch)
    st.text_area(
        "Draft (not sent: the app never sends it)",
        value=draft["subject"] + "\n\n" + draft["body"],
        height=380,
        key=f"desk_notice_{notice_customer}_{as_of:%Y%m%d}",
    )

st.subheader("What could a delay cost?")
if ctx.role in ROLES_THAT_CAN_SEE_COSTS:
    st.caption(
        "The open orders behind the vendor chosen above, valued AT COST (customer orders have no price). A cost of waiting is only worked out from the rates you give: "
        "the app knows no penalty or carrying rate. It is an upper bound if every one of those orders were delayed, not a forecast."
    )
    delay_days = st.slider("Days of delay", 1, 60, 7, key="desk_cost_days")
    penalty_rate = st.number_input(
        "Penalty per day, in % of the order value (your rate; 0 if none)",
        0.0,
        100.0,
        0.0,
        0.1,
        key="desk_cost_penalty",
    )
    carrying_rate = st.number_input(
        "Carrying cost per year, in % of the value (your rate; 0 if none)",
        0.0,
        100.0,
        0.0,
        0.5,
        key="desk_cost_carrying",
    )
    cost_scope = st.radio(
        "Which orders",
        list(cost_of_delay.SCOPES),
        format_func={
            "all": "All open orders behind the vendor",
            "after_shortage": "Only orders due on or after a projected shortage",
        }.get,
        horizontal=True,
        key="desk_cost_scope",
    )
    estimate = cost_of_delay.estimate(
        tables, as_of, trace_vendor, delay_days, penalty_rate, carrying_rate, cost_scope
    )
    st.text(cost_of_delay.estimate_as_text(estimate))
    if estimate["products"]:
        st.dataframe(cost_of_delay.estimate_frame(estimate), hide_index=True, width="stretch")
else:
    st.caption("Costs are shown to managers, stewards and admins.")

st.subheader("Is the safety stock right?")
st.caption(
    "A standard formula (95% service level) from the daily use of the last 60 days and the lead time of the last received orders gives the safety stock the data supports. "
    "RAISE: the safety stock is below 0.75 times that. Too high: above twice that. Excess: more than two lots on hand above the safety stock. Changing a safety stock is a decision for a person."
)
stock_rows = inventory.stock_advice(tables, as_of)
st.write(inventory.advice_as_text(stock_rows, as_of, 3).split("\n")[0])
_advice = inventory.advice_frame(stock_rows)
if len(_advice):
    st.dataframe(_advice, hide_index=True, width="stretch")
st.subheader("Are carriers or customers causing trouble?")
st.caption(
    "Three rules, each comparing the last 14 days with the 90 days before: a carrier that takes clearly longer to deliver, a carrier that charges clearly more per unit, and one customer whose orders "
    "wait 14 days or more while the others do not. A rule that fires says where to look, not why."
)
logistics_found = logistics_alerts.run_logistics_detectors(tables, as_of)
st.write(logistics_alerts.alerts_as_text(logistics_found, as_of, tables).split("\n")[0])
if logistics_found:
    st.dataframe(logistics_alerts.alerts_frame(logistics_found), hide_index=True, width="stretch")
if not logistics_alerts.has_carrier_data(tables):
    st.caption(
        "This dataset has no carrier data, so the two carrier rules say nothing. Regenerate the practice data to get them."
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
            f"{result['materials_hurt']} of {result['materials_checked']} materials get worse. "
            f"The worst: {whatif.worst_effect(result)}."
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
