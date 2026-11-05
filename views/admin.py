"""
views/admin.py - settings for the people who RUN the app (admins only).

Optional task (medium 8): keep developer settings away from normal users.
streamlit_app.py only shows this page to users with the "admin" role.

Sections:
  1. Users          -> create and remove accounts            (medium 4)
  2. AI model       -> which model answers questions          (easy 3, medium 7)
  3. Usage and cost -> tokens and cost per user, token prices (medium 1)
  4. Feedback       -> what users rated, and their comments   (medium 5)
  5. Tracing        -> is LangSmith on?                       (hard 2)
  6. Security log   -> what the safety guard blocked          (medium 8)
  7. Instructions   -> the AI's current system prompt

THE CONCEPTS USED HERE
    Roles              -> lock 2 of 2: the role is checked again on this page
    Choosing models    -> section 2: switch the model without changing code (Sprint 3, Part 5)
    Cost per task      -> section 3: tokens and cost per user          (Part 5)
    Observability      -> section 5: LangSmith tracing                 (Part 1)
    Audit trail        -> section 6: everything the guards blocked     (Part 5)
    Dynamic prompt     -> section 7: the instructions the AI really gets (Part 2)
"""

import pandas as pd
import streamlit as st

from app import memory
from app.config import AVAILABLE_MODELS, LANGSMITH_PROJECT, ROLES, langsmith_enabled
from app.prompts import get_analyst_prompt
from app.ui.components import page_header
from app.ui.session import current_user

user = current_user()
page_header(
    "Admin",
    "Settings for the people who run InsightHub. Normal users never see this page.",
    eyebrow="Manage",
)

# Defence in depth: even if someone reached this page, check the role again.
# ROLES, lock 2 of 2 (lock 1 is in streamlit_app.py, where this page is only
# registered for admins). This is the BACKUP, in case lock 1 is ever changed.
if user is None or user.role != "admin":
    st.error("Only admins can open this page.")
    st.stop()


# ---------------------------------------------------------------------------
# 1. Users
# ---------------------------------------------------------------------------
with st.container(border=True):  # each section is a card
    st.subheader("Users")
    users = memory.list_users()
    st.dataframe(
        pd.DataFrame(
            [
                {
                    "Username": u.user_id,
                    "Name": u.display_name,
                    "Role": u.role,
                    "Answer style": u.answer_style,
                }
                for u in users
            ]
        ),
        hide_index=True,
    )

    with st.form(
        "new_user", clear_on_submit=True
    ):  # clear_on_submit empties the fields after saving
        st.markdown("**Add a user**")
        left, right = st.columns(2)
        new_id = left.text_input("Username (letters and digits)")
        new_name = right.text_input("Full name")
        new_password = left.text_input("Password (at least 8 characters)", type="password")
        new_role = right.selectbox("Role", list(ROLES), format_func=lambda r: ROLES[r])
        if st.form_submit_button("Add user", type="primary"):
            error = memory.create_user(new_id, new_name, new_password, new_role)
            if error:
                st.error(error)
            else:
                st.success(f"User '{new_id.strip().lower()}' added.")
                st.rerun()

    # Reset a password (the user keeps their conversations and preferences)
    with st.form("reset_password", clear_on_submit=True):
        st.markdown("**Reset a password**")
        left, right = st.columns(2)
        reset_id = left.selectbox("User", [u.user_id for u in users])
        reset_to = right.text_input("New password (at least 8 characters)", type="password")
        if st.form_submit_button("Reset password"):
            error = memory.reset_password(reset_id, reset_to)
            if error:
                st.error(error)
            else:
                st.success(
                    f"Password for '{reset_id}' changed. Tell them the new password in person."
                )

    removable = [
        u.user_id for u in users if u.user_id != user.user_id
    ]  # you cannot remove yourself
    if removable:
        left, right = st.columns([3, 1], vertical_alignment="bottom")
        to_remove = left.selectbox(
            "Remove a user",
            removable,
            help="Also deletes their conversations, preferences and feedback.",
        )
        if right.button("Remove", icon=":material/person_remove:"):
            memory.delete_user(to_remove)
            st.success(f"User '{to_remove}' and all their data removed.")
            st.rerun()


# ---------------------------------------------------------------------------
# 2. AI model
# ---------------------------------------------------------------------------
with st.container(border=True):  # each section is a card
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
        st.success(f"Saved. New questions now use {choice}.")


# ---------------------------------------------------------------------------
# 3. Usage and cost
# ---------------------------------------------------------------------------
with st.container(border=True):  # each section is a card
    st.subheader("Usage and cost")
    st.caption(
        "If OpenRouter reports the real cost, it is used. Otherwise the cost is "
        "calculated from the prices below (copy them from the model's page on openrouter.ai)."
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


# ---------------------------------------------------------------------------
# 4. Feedback
# ---------------------------------------------------------------------------
with st.container(border=True):  # each section is a card
    st.subheader("Feedback")
    st.caption(
        "Comments on thumbs-down answers are added to that user's AI instructions, "
        "so the AI avoids the same problem next time."
    )
    up, down = memory.feedback_summary()
    left, right = st.columns(2)
    left.metric("Thumbs up", up, border=True)
    right.metric("Thumbs down", down, border=True)
    feedback = memory.list_feedback()
    if feedback:
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "When": f.created_at,
                        "User": f.user_id,
                        "Rating": "Up" if f.rating == 1 else "Down",
                        "Question": f.question,
                        "Comment": f.comment,
                    }
                    for f in feedback
                ]
            ),
            hide_index=True,
        )


# ---------------------------------------------------------------------------
# 5. LangSmith tracing
# ---------------------------------------------------------------------------
with st.container(border=True):  # each section is a card
    st.subheader("Tracing (LangSmith)")
    if langsmith_enabled():
        st.success(
            f"Tracing is on. Every question is recorded in the LangSmith project "
            f"'{LANGSMITH_PROJECT}' as a run named 'InsightHub question'.",
            icon=":material/timeline:",
        )
        st.link_button("Open LangSmith", "https://smith.langchain.com")
    else:
        st.info(
            "Tracing is off. To turn it on, add these lines to .env and restart:",
            icon=":material/timeline:",
        )
        st.code(
            "LANGSMITH_TRACING=true\nLANGSMITH_API_KEY=your-langsmith-key\nLANGSMITH_PROJECT=insighthub",
            language=None,
        )


# ---------------------------------------------------------------------------
# 6. Security log
# ---------------------------------------------------------------------------
with st.container(border=True):  # each section is a card
    st.subheader("Security log")
    st.caption(
        "Requests the safety guard blocked: suspicious questions, unsafe SQL "
        "and unsafe preferences."
    )
    events = memory.list_security_events()
    if events:
        st.dataframe(
            pd.DataFrame(
                [{"When": e.happened_at, "What": e.kind, "Details": e.detail} for e in events]
            ),
            hide_index=True,
        )
    else:
        st.caption("Nothing blocked yet.")


# ---------------------------------------------------------------------------
# 7. The AI's instructions (shown for the signed-in admin)
# ---------------------------------------------------------------------------
with st.expander("Current instructions sent to the AI (your own, as the signed-in admin)"):
    st.code(
        get_analyst_prompt(
            preferences=[p.text for p in memory.list_preferences(user.user_id)],
            user_name=user.display_name,
            answer_style=user.answer_style,
            feedback_lessons=memory.feedback_lessons(user.user_id),
        ),
        language=None,
    )
