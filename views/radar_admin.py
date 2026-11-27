# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
views/radar_admin.py - Admin: everything for the people who run the app, in one place (admins only).

Five tabs instead of two separate admin pages:
    People and roles     add, remove or change a person; who sees which data; which tools the AI is offered
    AI model and cost    which model answers, what it costs, the instructions it gets
    Data and privacy     where the data goes, is tracing on
    Safety log           what the safety guard blocked
    Radar checks         run the daily rules up to a day; how well the radar finds problems; ratings of answers

Hiding the page in the menu is lock 1; radar_page.start(admin_only=True) is lock 2.
"""

import pandas as pd
import streamlit as st

from app import memory
from app.config import (
    AVAILABLE_MODELS,
    LANGSMITH_PROJECT,
    langsmith_enabled,
    where_data_goes,
)
from app.config import ROLES as SIGN_IN_ROLES
from radar import alert_check, config, store
from radar import page as radar_page
from radar.departments import (
    ALL_TOOLS,
    BASE_TOOLS,
    COST_TOOLS,
    DELIVERY_TOOLS,
    DEPARTMENTS,
    IMPACT_TOOLS,
    PLANNING_TOOLS,
    PURCHASING_TOOLS,
    TOOLS_BY_DEPARTMENT,
)
from radar.departments import ROLES as RADAR_ROLES
from radar.prompts import get_radar_prompt

user, ctx = radar_page.start(
    "Admin",
    "People, the AI model, where data goes and what the safety guard blocked. Only admins see this page.",
    need_data=False,
    admin_only=True,
)

people_tab, model_tab, privacy_tab, safety_tab, checks_tab = st.tabs(
    ["People and roles", "AI model and cost", "Data and privacy", "Safety log", "Radar checks"]
)

# ---------------------------------------------------------------------------
# 1. People and roles
# ---------------------------------------------------------------------------
with people_tab:
    users = memory.list_users()  # every user of the app
    rows = []
    for person in users:
        profile = store.get_profile(person.user_id)  # saved by an admin, or None
        rows.append(
            {
                "User": person.user_id,
                "Name": person.display_name,
                "Can sign in as": person.role,
                "Department": profile["department"]
                if profile
                else ("All" if person.role == "admin" else "(none yet)"),
                "Radar role": profile["role"]
                if profile
                else ("admin" if person.role == "admin" else "(none yet)"),
            }
        )
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")

    with st.expander("Add a person"):  # noqa: SIM117  (a form inside an expander: two lines read clearly)
        with st.form("new_user", clear_on_submit=True):  # the fields are emptied after saving
            left, right = st.columns(2)
            new_id = left.text_input("Username (letters and digits)", key="new_user_id")
            new_name = right.text_input("Full name", key="new_user_name")
            new_password = left.text_input(
                "Password (at least 8 characters)", type="password", key="new_user_password"
            )
            new_sign_in = right.selectbox(
                "Can sign in as",
                list(SIGN_IN_ROLES),
                format_func=lambda r: SIGN_IN_ROLES[r],
                key="new_user_sign_in",
            )
            new_department = left.selectbox(
                "Department", [*DEPARTMENTS, "All"], key="new_user_department"
            )
            new_radar_role = right.selectbox(
                "Radar role", list(RADAR_ROLES), index=1, key="new_user_radar_role"
            )
            if st.form_submit_button("Add person", type="primary"):
                error = memory.create_user(new_id, new_name, new_password, new_sign_in)
                if error:
                    st.error(error)
                else:
                    created = new_id.strip().lower()
                    store.set_profile(created, new_department, new_radar_role)
                    store.log_event(
                        user.user_id,
                        "person added",
                        f"{created}: {new_department}, {new_radar_role}",
                    )  # audit trail
                    st.success(f"'{created}' added to {new_department} as {new_radar_role}.")
                    st.rerun()

    st.subheader("Change a person's department and role")
    left, middle, right = st.columns(3)
    chosen = left.selectbox("User", [p.user_id for p in users], key="radar_assign_user")
    department = middle.selectbox(
        "Department", [*DEPARTMENTS, "All"], key="radar_assign_department"
    )
    role = right.selectbox("Radar role", list(RADAR_ROLES), index=1, key="radar_assign_role")
    if st.button("Save department and role", type="primary"):
        store.set_profile(chosen, department, role)  # saved in radar.db
        store.log_event(
            user.user_id, "profile set", f"{chosen}: {department}, {role}"
        )  # audit trail
        st.success(f"{chosen} is now {role} in {department}.")
        st.rerun()

    with st.expander("Reset a password or remove a person"):
        with st.form("reset_password", clear_on_submit=True):
            left, right = st.columns(2)
            reset_id = left.selectbox("User", [p.user_id for p in users])
            reset_to = right.text_input("New password (at least 8 characters)", type="password")
            if st.form_submit_button("Reset password"):
                error = memory.reset_password(reset_id, reset_to)
                if error:
                    st.error(error)
                else:
                    store.log_event(user.user_id, "password reset", reset_id)  # audit trail
                    st.success(
                        f"Password for '{reset_id}' changed. Tell them the new password in person."
                    )
        removable = [
            p.user_id for p in users if p.user_id != user.user_id
        ]  # you cannot remove yourself
        if removable:
            left, right = st.columns([3, 1], vertical_alignment="bottom")
            to_remove = left.selectbox(
                "Remove a person",
                removable,
                help="Also deletes their saved settings.",
            )
            if right.button("Remove", icon=":material/person_remove:"):
                memory.delete_user(to_remove)
                store.log_event(user.user_id, "person removed", to_remove)  # audit trail
                st.success(f"'{to_remove}' and their settings were removed.")
                st.rerun()

    with st.expander("What each role may do"):
        st.markdown(
            "- **analyst**: reads alerts and asks questions about their own department.\n"
            "- **manager**: also asks for cost explanations and sees the approvals and audit page.\n"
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
        + sorted(IMPACT_TOOLS)
    )
    order += sorted(
        set(ALL_TOOLS) - set(order)
    )  # a tool in no group above still shows up: the table can never miss one again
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

# ---------------------------------------------------------------------------
# 2. AI model and cost
# ---------------------------------------------------------------------------
with model_tab:
    st.subheader("AI model")
    st.caption("OpenRouter lets us switch between providers by changing one name.")
    current = memory.current_model()
    options = list(AVAILABLE_MODELS)
    if current not in options:
        options.append(current)  # keep a custom model selectable
    choice = st.selectbox(
        "Model",
        options + ["Other (type a model name)"],
        index=options.index(current),
        format_func=lambda slug: (
            f"{AVAILABLE_MODELS[slug]} ({slug})" if slug in AVAILABLE_MODELS else slug
        ),
    )
    if choice == "Other (type a model name)":
        choice = st.text_input(
            "Model name from openrouter.ai/models", placeholder="provider/model-name"
        ).strip()
    if st.button("Save model", type="primary", disabled=not choice):
        memory.set_setting("model", choice)
        store.log_event(user.user_id, "model changed", choice)  # audit trail
        st.success(f"Saved. New questions now use {choice}.")

    st.subheader("Usage and cost")
    st.caption(
        "If OpenRouter reports the real cost, it is used. Otherwise the cost is calculated from the "
        "prices below (copy them from the model's page on openrouter.ai)."
    )
    price_in, price_out = memory.token_prices()
    left, right, button_col = st.columns([2, 2, 1], vertical_alignment="bottom")
    new_in = left.number_input(
        "USD per 1M input tokens", min_value=0.0, value=price_in or 0.0, format="%.4f"
    )
    new_out = right.number_input(
        "USD per 1M output tokens", min_value=0.0, value=price_out or 0.0, format="%.4f"
    )
    if button_col.button("Save prices"):
        memory.set_setting("price_input", str(new_in))
        memory.set_setting("price_output", str(new_out))
        st.success("Prices saved.")
    totals = memory.usage_totals()
    if totals:
        table = pd.DataFrame(
            totals, columns=["User", "Answers", "Input tokens", "Output tokens", "Cost (USD)"]
        )
        left, right = st.columns(2)
        left.metric(
            "Total tokens so far",
            f"{int(table['Input tokens'].sum() + table['Output tokens'].sum()):,}",
            border=True,
        )
        if table["Cost (USD)"].notna().any():  # at least one answer has a known cost
            right.metric(
                "Total cost so far", f"${table['Cost (USD)'].sum(skipna=True):.4f}", border=True
            )
        else:
            right.metric(
                "Total cost so far",
                "Unknown",
                help="Enter token prices above to calculate costs.",
                border=True,
            )
        st.dataframe(
            table,
            hide_index=True,
            column_config={"Cost (USD)": st.column_config.NumberColumn(format="$%.4f")},
        )
    else:
        st.caption("No questions answered yet.")

    with st.expander("The instructions the AI receives (yours, as the signed-in admin)"):
        st.code(get_radar_prompt(ctx), language=None)

# ---------------------------------------------------------------------------
# 3. Data and privacy
# ---------------------------------------------------------------------------
with privacy_tab:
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
    st.subheader("Tracing (LangSmith)")
    if langsmith_enabled():
        st.success(
            f"Tracing is on. Every question is recorded in the LangSmith project '{LANGSMITH_PROJECT}'.",
            icon=":material/timeline:",
        )
        st.link_button("Open LangSmith", "https://smith.langchain.com")
    else:
        st.info(
            "Tracing is off. To turn it on, add these lines to the .env file and restart the app:",
            icon=":material/timeline:",
        )
        st.code(
            "LANGSMITH_TRACING=true\nLANGSMITH_API_KEY=your-langsmith-key\nLANGSMITH_PROJECT=ai-erp-manager",
            language=None,
        )

# ---------------------------------------------------------------------------
# 4. Safety log
# ---------------------------------------------------------------------------
with safety_tab:
    st.caption(
        "Requests the safety guard blocked: suspicious questions, unsafe SQL and unsafe preferences. "
        "Everything people and the AI did is on the Approvals and audit page."
    )
    events = memory.list_security_events()
    if events:
        st.dataframe(
            pd.DataFrame(
                [{"When": e.happened_at, "What": e.kind, "Details": e.detail} for e in events]
            ),
            hide_index=True,
            width="stretch",
        )
    else:
        st.caption("Nothing blocked yet.")

# ---------------------------------------------------------------------------
# 5. Radar checks
# ---------------------------------------------------------------------------
with checks_tab:
    st.subheader("Check the factory data up to a day")
    until = alert_check.checked_until()
    st.caption(
        f"The last check covered data up to {until}."
        if until
        else "The radar hasn't checked the data yet."
    )
    end_date = st.date_input(
        "Check up to",
        value=alert_check.DEFAULT_CHECK_UNTIL,
        min_value=alert_check.EARLIEST_CHECK,
        max_value=alert_check.LATEST_CHECK,
        help="The radar goes through the factory day by day and uses only what was known on each day.",
    )
    if st.button("Run the check", type="primary"):
        if not config.EBIKE_DB_PATH.exists():
            st.error("The factory data isn't set up yet.")
        else:
            with st.spinner("Checking the factory data. This takes about 20 seconds."):
                found, new = alert_check.run_checks(end_date)
            store.log_event(
                user.user_id, "check run", f"up to {end_date.isoformat()}"
            )  # audit trail
            st.success(f"Check finished: {found} alerts found, {new} of them new.")

    st.subheader("How well does the radar find problems?")
    shown = False
    for name in ("dev", "heldout"):
        path = config.PROJECT_ROOT / "evaluation" / "results" / f"radar_{name}.md"
        if path.exists():
            st.markdown(path.read_text(encoding="utf-8"))
            shown = True
    if not shown:
        st.info("Results aren't available yet.")

    st.subheader("Ratings of the radar's answers")
    summary = store.feedback_summary()
    left, right = st.columns(2)
    left.metric("Thumbs up", summary["up"], border=True)
    right.metric("Thumbs down", summary["down"], border=True)
    ratings = store.list_feedback()
    if ratings:
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "When": r["created"],
                        "User": r["user_id"],
                        "Rating": "Up" if r["rating"] == "up" else "Down",
                        "Question": r["question"],
                        "Comment": r["comment"],
                    }
                    for r in ratings
                ]
            ),
            hide_index=True,
            width="stretch",
        )
