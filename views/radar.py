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

from app import memory  # the list of users (for admins), and the checkpointer
from app.ui.components import page_header  # the shared page title
from app.ui.session import current_user  # who is signed in
from radar import config, db, desk, purchasing, service, simulator, store, whatif
from radar import investigation_graph as graph_module
from radar import tools as radar_tools
from radar import ui as radar_ui
from radar.agent import build_radar_agent
from radar.context import context_for
from radar.departments import DEPARTMENTS, ROLES, ROLES_THAT_CAN_REQUEST_EMAIL
from radar.intake import graph as intake_graph
from radar.intake import service as intake_service
from radar.intake.schema import FIELD_NAMES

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

tab_alerts, tab_ask, tab_upload, tab_desks, tab_outbox, tab_results = st.tabs(
    ["Alerts", "Ask the radar", "Upload a file", "Desks", "Outbox and audit", "Results"]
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
        urgent = sum(1 for a in alerts if a["severity"] == "urgent")
        radar_ui.kpi_tiles(
            [
                {"label": "Alerts raised", "value": len(alerts), "caption": "in your view"},
                {
                    "label": "Urgent",
                    "value": urgent,
                    "caption": f"{urgent / len(alerts):.0%} of all alerts",
                    "tone": "urgent",
                },
                {
                    "label": "Warnings",
                    "value": sum(1 for a in alerts if a["severity"] == "warn"),
                    "caption": "worth a look",
                },
                {
                    "label": "Latest alert",
                    "value": max(a["first_detected"] for a in alerts),
                    "caption": "first detected",
                },
            ]
        )
        st.dataframe(
            radar_ui.alerts_frame(alerts), hide_index=True, width="stretch"
        )  # plain-word headings
        chosen_id = st.selectbox("Look at one alert", [a["alert_id"] for a in alerts])
        alert = store.get_alert(chosen_id)
        with st.container(border=True):  # the detail card from the design
            st.markdown(
                f"{radar_ui.severity_badge(alert['severity'])} {alert['department']} · first detected {alert['first_detected']}"
            )
            st.markdown(f"**{alert['message']}**".replace("$", "\\$"))
            with st.expander("Evidence: the numbers behind it"):
                st.json(alert["evidence"])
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

    def show_trace_and_feedback(index: int, message: dict) -> None:
        """Under an answer: seconds, tokens and cost, the steps behind it, and the Helpful / Not helpful buttons."""
        facts = []
        if message.get("elapsed_s") is not None:
            facts.append(f"{message['elapsed_s']} s")
        if message.get("tokens"):
            facts.append(f"{message['tokens']:,} tokens")
        if message.get("cost_usd") is not None:
            facts.append(f"${message['cost_usd']:.4f}")
        if facts:
            st.caption(" · ".join(facts))
        steps = message.get("steps") or []
        if steps:
            with st.expander(
                f"How I got this answer ({len(steps)} step{'s' if len(steps) != 1 else ''})"
            ):
                for number, step in enumerate(steps, start=1):
                    st.markdown(f"**{number}. `{step['tool']}`** {step['args'] or ''}")
                    st.code(
                        step["result"] if step["result"] is not None else "(waiting for approval)",
                        language="text",
                    )
        if message.get("rated"):
            st.caption(f"Thank you: you rated this answer '{message['rated']}'.")
            return
        question = next(
            (
                m["content"]
                for m in reversed(st.session_state.radar_chat[:index])
                if m["role"] == "user"
            ),
            "",
        )
        helpful, not_helpful, _ = st.columns([1, 1, 6])
        for column, rating, label, icon in (
            (helpful, "up", "Helpful", ":material/thumb_up:"),
            (not_helpful, "down", "Not helpful", ":material/thumb_down:"),
        ):
            if column.button(label, key=f"feedback_{rating}_{index}", icon=icon):
                store.save_feedback(
                    user.user_id,
                    st.session_state.radar_thread,
                    question,
                    message["content"],
                    rating,
                )
                message["rated"] = rating
                st.rerun()

    for index, message in enumerate(st.session_state.radar_chat):  # draw the conversation so far
        with st.chat_message(message["role"]):
            st.markdown(message["content"])
            if message["role"] == "assistant":
                show_trace_and_feedback(index, message)

    pending = st.session_state.radar_pending
    if pending:  # the agent PAUSED: a person must decide
        args = pending["args"]
        if pending["tool"] == "send_chase_email":  # a chase email to a VENDOR
            draft = store.get_chase_draft(args["draft_id"])
            st.warning(
                "The agent wants to send this chase email to a vendor. Nothing is sent until you decide."
            )
            if draft:
                to = purchasing.vendor_email(
                    desk.get_tables(str(config.EBIKE_DB_PATH)), draft["vendor_id"]
                )
                st.markdown(f"**To:** {to}  \n**Subject:** {draft['subject']}")
                st.text_area(
                    "Body", draft["body"], disabled=True, key="radar_email_body", height=260
                )
        elif pending["tool"] == "add_vendor_note":  # a note for the vendor's memory
            st.warning(
                "The agent wants to save this note to memory. It will show on the vendor's scorecard in future conversations."
            )
            st.markdown(f"**Vendor:** `{args['vendor_id']}`")
            st.text_area("Note", args["note"], disabled=True, key="radar_note_body")
            refused = desk.screen_note(args["note"])
            if refused:
                st.error(f"This note would be refused because it {refused}.")
        else:  # an alert email to the department's data steward
            st.warning(
                "The agent wants to send this alert email. Nothing is sent until you decide."
            )
            st.markdown(
                f"**To:** {config.DEPARTMENT_EMAILS.get(store.get_alert(args['alert_id'])['department'], '?')}  \n"
                f"**Alert:** `{args['alert_id']}`  \n**Subject:** {args['subject']}"
            )
            st.text_area("Body", args["body"], disabled=True, key="radar_email_body")
        approve_col, reject_col = st.columns(2)
        decision = None
        if approve_col.button(
            "Approve" if pending["tool"] == "add_vendor_note" else "Approve and send",
            type="primary",
        ):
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
            meta = {}
            try:
                meta = {k: outcome.get(k) for k in ("steps", "tokens", "cost_usd", "elapsed_s")}
            except NameError:  # the AI call failed before an outcome existed
                meta = {}
            st.session_state.radar_chat.append({"role": "assistant", "content": text, **meta})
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
            st.session_state.radar_chat.append(
                {
                    "role": "assistant",
                    "content": outcome["answer"],
                    **{k: outcome.get(k) for k in ("steps", "tokens", "cost_usd", "elapsed_s")},
                }
            )
        st.rerun()

# ---------------------------------------------------------------------------
# Tab 3: upload a purchase-order file (a WORKFLOW with a human gate, and ONE AI step)
# ---------------------------------------------------------------------------
NO_FIELD = "(none)"  # the choice "this column maps to no field"


def build_intake(use_ai: bool):
    """The intake graph, with the real AI if wanted and available, else with keyword matching only."""
    llm = None
    if use_ai:
        try:
            from app.llm import get_llm  # the same model and settings as the rest of the app

            llm = get_llm()
        except Exception as error:  # noqa: BLE001  no key, no internet: the page must still work
            st.warning(f"The AI is not available ({error}). Keyword matching is used instead.")
    return intake_graph.build_intake_graph(llm=llm, checkpointer=memory.get_checkpointer())


with tab_upload:
    if ctx.department not in ("Purchasing", "All"):
        st.info("Purchase-order files are handled by the Purchasing department and admins.")
    else:
        st.markdown(
            "Drop a purchase-order export from your ERP (CSV). The AI proposes which column is which, **you check it**, "
            "and only then are the radar's two purchase-order rules run on it. The AI sees only column names and a few "
            "masked sample values, never the whole file."
        )
        uploaded = st.file_uploader("Purchase-order export (CSV)", type=["csv"], key="intake_file")
        use_ai = st.checkbox(
            "Use the AI for the mapping (otherwise keyword matching only)", value=True
        )
        if uploaded is not None:
            file_id = f"{uploaded.name}:{uploaded.size}"
            if (
                st.session_state.get("intake_file_id") != file_id
            ):  # a new file: forget the previous review
                st.session_state.update(
                    intake_file_id=file_id,
                    intake_thread=memory.new_thread_id(),
                    intake_review=None,
                    intake_result=None,
                )
            if st.button("Check the file", type="primary"):
                with st.spinner("Reading the file and proposing a mapping..."):
                    outcome = intake_service.start(
                        build_intake(use_ai),
                        uploaded.name,
                        uploaded.getvalue(),
                        st.session_state.intake_thread,
                        user.user_id,
                    )
                st.session_state.intake_review = outcome.get("review")
                st.session_state.intake_result = (
                    None if outcome["status"] == "needs_review" else outcome
                )
        review = st.session_state.get("intake_review")
        if review:  # the graph is PAUSED: show the proposal and wait for a person
            findings = review["findings"]
            st.caption(
                f"{review['info']['rows']:,} rows, {review['info']['columns']} columns, delimiter '{review['info']['delimiter']}', "
                f"{review['info']['encoding']}. Mapping source: {review['ai_note']}."
            )
            if findings["formula_cells"] or findings["injection_cells"]:
                st.warning(
                    f"{len(findings['formula_cells'])} formula cell(s) and {len(findings['injection_cells'])} cell(s) with hidden "
                    "instructions were blanked. They are never run and never shown to the AI."
                )
            if findings["personal_columns"]:
                st.info(
                    "Personal data found in: "
                    + ", ".join(findings["personal_columns"])
                    + ". Their values are masked."
                )
            by_column = {m["source_column"]: m for m in review["proposal"]["mappings"]}
            rows = [
                {
                    "File column": c["name"],
                    "Examples": ", ".join(c["samples"]),
                    "Maps to": by_column.get(c["name"], {}).get("target_field") or NO_FIELD,
                    "Confidence": by_column.get(c["name"], {}).get("confidence", 0.0),
                    "Why": by_column.get(c["name"], {}).get("reason", ""),
                }
                for c in review["columns"]
            ]
            edited = st.data_editor(
                pd.DataFrame(rows),
                hide_index=True,
                width="stretch",
                disabled=["File column", "Examples", "Confidence", "Why"],
                column_config={
                    "Maps to": st.column_config.SelectboxColumn(
                        "Maps to", options=[NO_FIELD, *FIELD_NAMES], required=True
                    )
                },
                key="intake_editor",
            )
            for problem in review["validation"]["problems"]:
                st.warning(problem)
            date_choice = {}
            for field in review["ambiguous_dates"]:
                pick = st.radio(
                    f"The dates in '{field}' could be day first or month first. Which is it?",
                    ["Day first (31/12/2026)", "Month first (12/31/2026)"],
                    key=f"intake_date_{field}",
                    index=None,
                )
                if pick:
                    date_choice[field] = "dayfirst" if pick.startswith("Day") else "monthfirst"
            approve_col, reject_col = st.columns(2)
            decision = None
            if approve_col.button("Approve and run the rules", type="primary"):
                decision = "approve"
            if reject_col.button("Reject this mapping"):
                decision = "reject"
            if decision:
                table_mapping = {
                    row["Maps to"]: row["File column"]
                    for _, row in edited.iterrows()
                    if row["Maps to"] != NO_FIELD
                }
                action = (
                    "reject"
                    if decision == "reject"
                    else ("approve" if table_mapping == review["validation"]["mapping"] else "edit")
                )
                with st.spinner("Loading the file and running the rules..."):
                    result = intake_service.decide(
                        build_intake(use_ai),
                        st.session_state.intake_thread,
                        action,
                        user.user_id,
                        mapping=table_mapping,
                        date_choice=date_choice,
                    )
                st.session_state.intake_review = None
                st.session_state.intake_result = result
                st.rerun()
        result = st.session_state.get("intake_result")
        if result:  # the graph finished (or stopped)
            if result["status"] == "done":
                report = result["report"]
                st.success(
                    f"Loaded {report['rows_out']:,} of {report['rows_in']:,} rows ({report['duplicates_removed']} duplicates removed). "
                    f"Rules run: {', '.join(result['rules_run'])}. Alerts raised: {len(result['alerts'])}."
                )
                if result["alerts"]:
                    st.dataframe(
                        pd.DataFrame(result["alerts"])[
                            ["first_detected", "severity", "alert_type", "entity", "message"]
                        ],
                        hide_index=True,
                        width="stretch",
                    )
                st.caption(
                    "These alerts also appear in the Alerts tab and can be investigated and e-mailed like the factory alerts."
                )
            elif result["status"] == "needs_date_decision":
                st.error(result["error"] + " Choose day first or month first and approve again.")
            elif result["status"] == "needs_fix":
                st.error("The mapping is incomplete: " + " ".join(result["validation"]["problems"]))
            else:
                st.error(result.get("error") or "The file was not loaded.")
        with st.expander(
            "Remembered mappings (the next file with the same headers needs no AI call)"
        ):
            remembered = store.list_mappings()
            if not remembered:
                st.caption(
                    "Nothing remembered yet. An approved mapping is remembered per set of column headers."
                )
            for item in remembered:
                st.write(
                    f"`{item['signature']}`: {item['mapping']} (approved by {item['approved_by']}, used {item['uses']} times)"
                )
                if st.button("Forget", key=f"forget_{item['signature']}"):
                    store.forget_mapping(item["signature"])
                    st.rerun()

# ---------------------------------------------------------------------------
# Tab 4: desks (no AI: the same code the agent's tools use, for people who just want the numbers)
# ---------------------------------------------------------------------------
with tab_desks:
    tables = desk.get_tables(str(config.EBIKE_DB_PATH))
    today = st.date_input(
        "Today in the practice factory",
        value=pd.Timestamp(config.SIM_TODAY).date(),
        min_value=date(2025, 10, 2),
        max_value=date(2026, 9, 30),
        key="desk_day",
    )
    as_of = pd.Timestamp(today)
    if ctx.department in ("Purchasing", "All"):
        st.subheader("Purchasing desk")
        late = purchasing.find_overdue(tables, as_of)
        if late.empty:
            st.info("No purchase order is more than 3 days past its promised date on this day.")
        else:
            summary = purchasing.overdue_by_vendor(late)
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
                    store.set_chase_status(
                        draft["draft_id"], "approved"
                    )  # your click IS the approval
                    store.log_event(user.user_id, "chase email approved", draft["draft_id"])
                    message = desk.send_chase_email_impl(ctx, draft["draft_id"])
                    (st.error if message.startswith("ERROR") else st.success)(message)
            else:
                st.caption("Only data stewards and admins may send chase emails.")
        st.markdown("#### Vendor scorecard")
        card_vendor = st.selectbox(
            "Vendor", sorted(tables["vendors"]["vendor_id"]), key="desk_card_vendor"
        )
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
            (st.error if message.startswith("ERROR") else st.success)(message)
            st.rerun() if not message.startswith("ERROR") else None
        for note in store.list_vendor_notes(card_vendor):
            st.write(f"#{note['id']} ({note['created'][:10]}, {note['author']}): {note['note']}")
            if st.button("Forget this note", key=f"forget_note_{note['id']}"):
                store.forget_vendor_note(note["id"])
                st.rerun()
    if ctx.department in ("Logistics", "All"):
        st.subheader("Planning desk: what if a vendor is late?")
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
                st.dataframe(
                    pd.DataFrame(result["rows"])[columns], hide_index=True, width="stretch"
                )
    if ctx.department == "Production":
        st.info(
            "The desks are for Purchasing and Logistics. Production uses the Alerts and Ask tabs."
        )


# ---------------------------------------------------------------------------
# Tab 5: outbox and audit log
# ---------------------------------------------------------------------------
with tab_outbox:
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

# ---------------------------------------------------------------------------
# Tab 6: results of the backtest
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
