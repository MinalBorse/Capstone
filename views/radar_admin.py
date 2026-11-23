# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
views/radar_admin.py - Departments and roles: who sees which data, and which tools the AI is offered for them.

Admins only. Hiding the page in the menu is lock 1; radar_page.start(admin_only=True) is lock 2.
"""

import pandas as pd
import streamlit as st

from app import memory
from app.config import where_data_goes
from radar import page as radar_page
from radar import store
from radar.departments import (
    ALL_TOOLS,
    BASE_TOOLS,
    COST_TOOLS,
    DELIVERY_TOOLS,
    DEPARTMENTS,
    PLANNING_TOOLS,
    PURCHASING_TOOLS,
    ROLES,
    TOOLS_BY_DEPARTMENT,
)

user, ctx = radar_page.start(
    "Departments and Roles",
    "Who may see which data, and which tools the AI is offered for them. The system checks this again on every call, so a wrong choice by the AI cannot widen access.",
    need_data=False,
    admin_only=True,
)

users = memory.list_users()  # every user of the app

st.subheader("Where does the data go?")
facts = where_data_goes()
st.caption(f"The AI model runs on: {facts['model']}. Tracing: {facts['tracing']}.")
if facts["stays_local"]:
    st.success(
        "Company data stays on this computer: the model runs here and no tracing service gets the prompts."
    )
else:
    st.warning(
        "Company data leaves this computer: "
        + "; ".join(facts["doors"])
        + ". Fine for the made-up practice data, a decision for real data."
    )

st.subheader("People")
rows = []
for person in users:
    profile = store.get_profile(person.user_id)  # saved by an admin, or None
    rows.append(
        {
            "User": person.user_id,
            "Name": person.display_name,
            "Department": profile["department"]
            if profile
            else ("All" if person.role == "admin" else "(none yet)"),
            "Radar role": profile["role"]
            if profile
            else ("admin" if person.role == "admin" else "(none yet)"),
        }
    )
st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")

st.subheader("Change a person's department and role")
left, middle, right = st.columns(3)
chosen = left.selectbox("User", [p.user_id for p in users], key="radar_assign_user")
department = middle.selectbox("Department", [*DEPARTMENTS, "All"], key="radar_assign_department")
role = right.selectbox("Radar role", list(ROLES), index=1, key="radar_assign_role")
if st.button("Save department and role", type="primary"):
    store.set_profile(chosen, department, role)  # saved in radar.db
    store.log_event(user.user_id, "profile set", f"{chosen}: {department}, {role}")  # audit trail
    st.success(f"{chosen} is now {role} in {department}.")
    st.rerun()

with st.expander("What each role may do"):
    st.markdown(
        "- **analyst**: reads alerts and asks questions about their own department.\n"
        "- **manager**: also asks for cost explanations and sees the outbox and audit pages.\n"
        "- **steward**: also approves and sends e-mails (every e-mail still needs the approval click).\n"
        "- **admin**: sees all departments, assigns roles and reads the audit log."
    )

st.subheader("Tools offered to the AI, by department")
st.caption(
    f"Admins get all {len(ALL_TOOLS)}. A tool a department is not offered is refused again by the system if the AI asks for it."
)
order = (
    sorted(BASE_TOOLS)
    + sorted(COST_TOOLS)
    + sorted(PURCHASING_TOOLS)
    + sorted(PLANNING_TOOLS)
    + sorted(DELIVERY_TOOLS)
)
matrix = pd.DataFrame(
    {
        "Tool": order,
        **{
            dept: ["Yes" if tool in TOOLS_BY_DEPARTMENT[dept] else "No" for tool in order]
            for dept in DEPARTMENTS
        },
    }
)
st.dataframe(matrix, hide_index=True, width="stretch")
