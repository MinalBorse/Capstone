# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
views/radar.py - the Risk Radar page (capstone).

WHAT HAPPENS ON EVERY RERUN OF THIS PAGE (Streamlit reruns the whole script after every click)
  1. find out who is signed in, and which department and role they have
  2. admins can give users a department and a role
  3. four tabs:
       Alerts          replay the factory, see the alerts of my department, find the cause (no AI)
       Ask the radar   chat with the agent; if it proposes an alert email, a person approves or rejects it
       Outbox          the emails that were sent, and the audit log
       Results         the backtest numbers (evaluation/results)

THE CONCEPTS USED HERE
    Front end              Streamlit pages, tabs, session state, buttons        (evaluation criterion)
    Human-in-the-loop      Approve / Reject buttons resume a paused agent       (Sprint 3, Part 4)
    Context                the user's department and role come from RadarContext (Sprint 3, Part 2)
    Pipeline vs agent      the alert list is a PIPELINE (rules, no AI); the chat is the AGENT (Part 1)
"""

from datetime import date  # the replay end date

import pandas as pd  # tables for display
import streamlit as st  # the front-end library

from app import memory  # the list of users (for admins)
from app.ui.components import page_header  # the shared page title
from app.ui.session import current_user  # who is signed in
from radar import config, db, service, simulator, store
from radar import investigation_graph as graph_module
from radar import tools as radar_tools
from radar.agent import build_radar_agent
from radar.context import context_for
from radar.departments import DEPARTMENTS, ROLES

user = current_user()  # streamlit_app.py only shows this page when someone is signed in
page_header(
    "Risk Radar",
    "Rules find the risks, a small AI team finds the cause, a person approves every alert email.",
    eyebrow="Capstone",
)

ctx = context_for(user)  # the user WITH a department and a role

# ---------------------------------------------------------------------------
# Admins: give users a department and a role
# ---------------------------------------------------------------------------
if user.role == "admin":
    with st.expander("Admin: departments and roles"):
        users = [u.user_id for u in memory.list_users()]  # every user of the app
        chosen = st.selectbox("User", users, key="radar_assign_user")
        department = st.selectbox("Department", list(DEPARTMENTS), key="radar_assign_department")
        role = st.selectbox("Radar role", list(ROLES), index=1, key="radar_assign_role")
        if st.button("Save department and role"):
            store.set_profile(chosen, department, role)  # saved in radar.db
            store.log_event(user.user_id, "profile set", f"{chosen}: {department}, {role}")
            st.success(f"{chosen} is now {role} in {department}.")
            ctx = context_for(user)  # in case the admin changed their own profile

if ctx is None:  # a normal user nobody has assigned yet
    st.info("You have no department yet. Ask an admin to assign one on this page.")
    st.stop()  # nothing below runs

with st.sidebar:
    st.caption(f"Risk Radar: **{ctx.department}**, role **{ctx.role}**")

if not config.EBIKE_DB_PATH.exists():  # the practice data has not been created yet
    st.error(
        "The e-bike data is missing. Create it with: `uv run python datasets/ebike/generate.py`"
    )
    st.stop()

tab_alerts, tab_ask, tab_outbox, tab_results = st.tabs(
    ["Alerts", "Ask the radar", "Outbox and audit", "Results"]
)

# ---------------------------------------------------------------------------
# Tab 1: alerts (a PIPELINE: no AI, no cost)
# ---------------------------------------------------------------------------
with tab_alerts:
    st.markdown("The radar replays the factory day by day with only the data known on each day.")
    end_date = st.date_input(
        "Replay up to",
        value=date(2026, 4, 30),
        min_value=date(2025, 10, 2),
        max_value=date(2026, 9, 30),
    )
    if st.button("Run the radar over the past", type="primary"):
        with st.spinner("Replaying the factory day by day (about 20 seconds for 8 months)..."):
            tables = db.load_tables(config.EBIKE_DB_PATH)  # read the factory data
            found = simulator.replay(
                tables, "2025-10-01", end_date.isoformat()
            )  # the five rules, every day
            new = store.save_alerts(found)  # keep the alerts
        st.success(f"{len(found)} alerts raised, {new} of them new.")

    alerts = store.list_alerts(ctx.department)  # only this user's department (admins: all)
    if not alerts:
        st.info("No alerts yet. Click the button above.")
    else:
        frame = pd.DataFrame(alerts)[
            ["first_detected", "severity", "alert_type", "entity", "status", "message"]
        ]
        st.dataframe(frame, hide_index=True, width="stretch")
        chosen_id = st.selectbox("Look at one alert", [a["alert_id"] for a in alerts])
        alert = store.get_alert(chosen_id)
        st.json(alert["evidence"], expanded=False)  # the numbers behind it
        if st.button("Find the likely cause (three specialists in parallel, no AI cost)"):
            _, graph = radar_tools._investigator(str(config.EBIKE_DB_PATH))  # the cached graph
            run = graph_module.investigate(graph, alert)
            st.write(run["summary"])
            st.dataframe(pd.DataFrame(run["ranking"]), hide_index=True, width="stretch")

# ---------------------------------------------------------------------------
# Tab 2: ask the radar (the AGENT, with human approval for emails)
# ---------------------------------------------------------------------------
with tab_ask:
    st.session_state.setdefault(
        "radar_thread", memory.new_thread_id()
    )  # one thread = one conversation
    st.session_state.setdefault("radar_chat", [])  # the messages shown on screen
    st.session_state.setdefault("radar_pending", None)  # an email waiting for a decision

    for message in st.session_state.radar_chat:  # draw the conversation so far
        with st.chat_message(message["role"]):
            st.markdown(message["content"])

    pending = st.session_state.radar_pending
    if pending:  # the agent PAUSED: a person must decide
        args = pending["args"]
        st.warning("The agent wants to send this alert email. Nothing is sent until you decide.")
        st.markdown(
            f"**To:** {config.DEPARTMENT_EMAILS.get(store.get_alert(args['alert_id'])['department'], '?')}  \n"
            f"**Alert:** `{args['alert_id']}`  \n**Subject:** {args['subject']}"
        )
        st.text_area("Body", args["body"], disabled=True, key="radar_email_body")
        approve_col, reject_col = st.columns(2)
        decision = None
        if approve_col.button("Approve and send", type="primary"):
            decision = True
        if reject_col.button("Reject"):
            decision = False
        if decision is not None:  # the person clicked
            try:
                outcome = service.decide(
                    build_radar_agent(), st.session_state.radar_thread, ctx, approve=decision
                )
                text = outcome["answer"] or "Done."
            except Exception as error:  # noqa: BLE001  a page must never crash on a model or network problem  # a model or network problem
                text = f"Something went wrong: {error}"
            st.session_state.radar_chat.append({"role": "assistant", "content": text})
            st.session_state.radar_pending = None
            st.rerun()  # redraw the page without the approval box

    question = st.chat_input(
        "Ask about the alerts, a cause, a cost change ...", disabled=bool(pending)
    )
    if question:
        st.session_state.radar_chat.append({"role": "user", "content": question})
        try:
            with st.spinner("The radar is working..."):
                outcome = service.ask(
                    build_radar_agent(), question, st.session_state.radar_thread, ctx
                )
        except Exception as error:  # noqa: BLE001  a page must never crash on a model or network problem  # no API key, no internet ...
            outcome = {"answer": f"The AI service is not available: {error}", "pending_email": None}
        if outcome["pending_email"]:
            st.session_state.radar_pending = outcome["pending_email"]
        else:
            st.session_state.radar_chat.append({"role": "assistant", "content": outcome["answer"]})
        st.rerun()

# ---------------------------------------------------------------------------
# Tab 3: outbox and audit log
# ---------------------------------------------------------------------------
with tab_outbox:
    if ctx.role in ("steward", "admin", "manager"):
        st.subheader("Emails sent (a dry run unless SMTP is configured)")
        st.dataframe(pd.DataFrame(store.list_outbox()), hide_index=True, width="stretch")
    if ctx.role == "admin":
        st.subheader("Audit log")
        st.dataframe(pd.DataFrame(store.audit_events()), hide_index=True, width="stretch")
    if ctx.role == "analyst":
        st.info("Outbox and audit log are for managers, stewards and admins.")

# ---------------------------------------------------------------------------
# Tab 4: results of the backtest
# ---------------------------------------------------------------------------
with tab_results:
    shown = False
    for name in ("dev", "heldout"):
        path = config.PROJECT_ROOT / "evaluation" / "results" / f"radar_{name}.md"
        if path.exists():
            st.markdown(path.read_text(encoding="utf-8"))
            shown = True
    if not shown:
        st.info("Run `uv run python evaluation/run_radar_backtest.py` to create the results.")
