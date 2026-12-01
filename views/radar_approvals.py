# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
views/radar_approvals.py - Approvals and audit: the emails sent, the feedback on answers and the audit log.
"""

import pandas as pd  # tables for display
import streamlit as st  # the front-end library

from radar import page as radar_page
from radar import store
from radar import ui as radar_ui

user, ctx = radar_page.start(
    "Approvals and audit",
    "Everything the AI wanted to do that needed a person, and a record of everything that happened.",
)

if ctx.role in ("steward", "admin", "manager"):
    emails = store.list_outbox()
    dry = [e for e in emails if e.get("mode") == "outbox"]
    st.subheader("E-mails a person approved")
    radar_ui.kpi_tiles(
        [
            {"label": "Approved", "value": len(emails), "caption": "each one by a person"},
            {
                "label": "Really sent",
                "value": len(emails) - len(dry),
                "caption": "through a mail server",
                "tone": "good" if len(emails) - len(dry) else "",
            },
            {"label": "Dry run only", "value": len(dry), "caption": "recorded here, not sent"},
        ]
    )
    if dry:
        st.info(
            f"{len(dry)} of {len(emails)} e-mails are a dry run: no mail server is set up, so they were recorded here and went to nobody.",
            icon=":material/info:",
        )
    if not emails:
        radar_ui.verdict(
            "info",
            "No e-mail has been approved yet",
            "A chase e-mail appears here after a person approves it.",
            label="Empty",
        )
    for email in emails[:20]:
        sent = email.get("mode") != "outbox"
        with st.expander(
            f"{'Sent' if sent else 'Dry run'} · to {email.get('to_addr', '')} · {email.get('subject', '')}",
            icon=":material/mail:",
        ):
            st.caption(
                f"Approved by {email.get('approved_by', '')} on {str(email.get('sent_at', '')).replace('T', ' ')} · for {email.get('alert_id', '')}"
            )
            st.text(email.get("body", ""))
    if emails:
        with st.expander("All e-mails as a table", icon=":material/table_rows:"):
            st.dataframe(pd.DataFrame(emails), hide_index=True, width="stretch")

    summary = store.feedback_summary()
    rated = summary["up"] + summary["down"]
    st.subheader("Feedback on answers")
    radar_ui.kpi_tiles(
        [
            {
                "label": "▲ Helpful",
                "value": summary["up"],
                "caption": "answers a person found useful",
                "tone": "good" if summary["up"] else "",
            },
            {
                "label": "▼ Not helpful",
                "value": summary["down"],
                "caption": "answers to look at",
                "tone": "urgent" if summary["down"] else "",
            },
            {
                "label": "Share helpful",
                "value": f"{summary['up'] / rated:.0%}" if rated else "-",
                "caption": f"of {rated} rated answer{'' if rated == 1 else 's'}",
            },
        ]
    )
    if rated:
        st.progress(
            summary["up"] / rated, text=f"{summary['up']} of {rated} rated answers were helpful"
        )
        if summary["down"]:
            st.warning(
                f"{summary['down']} answer{'' if summary['down'] == 1 else 's'} rated not helpful: read the question and the comment below.",
                icon=":material/warning:",
            )
        st.dataframe(
            radar_ui.feedback_frame(store.list_feedback()), hide_index=True, width="stretch"
        )
    else:
        radar_ui.verdict(
            "info",
            "No answer has been rated yet",
            "A rating appears here when a person presses Helpful or Not helpful under an answer.",
            label="Empty",
        )
    st.caption("Ratings are kept for people to read. They are not fed back to the assistant.")
if ctx.role == "admin":
    rules = store.list_answer_rules()
    kept_questions = store.list_regression_questions()
    not_helpful = [f for f in store.list_feedback() if f["rating"] == "down"]
    st.subheader("From feedback to rules")
    st.caption(
        "A rating changes nothing by itself. You read it, and you may write ONE short rule for the assistant. "
        "Only your own sentence reaches the assistant, never a person's comment. The rated question can be kept and asked again after every change."
    )
    radar_ui.kpi_tiles(
        [
            {
                "label": "Rules in force",
                "value": f"{len(rules)} of {store.MAX_ANSWER_RULES}",
                "caption": "each approved by an admin",
            },
            {
                "label": "Questions kept for testing",
                "value": len(kept_questions),
                "caption": "asked again after a change",
            },
            {
                "label": "Not helpful, to read",
                "value": len(not_helpful),
                "caption": "ratings a rule could answer",
                "tone": "urgent" if not_helpful else "",
            },
        ]
    )
    if st.session_state.get("rule_flash"):
        st.success(st.session_state.pop("rule_flash"), icon=":material/check_circle:")
    for rule in rules:
        text_part, button_part = st.columns([6, 1])
        text_part.markdown(
            f"**Rule {rule['id']}** · {rule['rule']}  \n:gray[approved by {rule['approved_by']} on {str(rule['created'])[:10]}]"
        )
        if button_part.button("Remove", key=f"rule_remove_{rule['id']}", icon=":material/delete:"):
            store.remove_answer_rule(rule["id"], user.user_id)
            st.rerun()
    for item in not_helpful[:10]:
        with st.expander(
            f"Not helpful · {str(item['question'])[:90]}", icon=":material/thumb_down:"
        ):
            st.caption("The answer that was rated")
            st.markdown(radar_ui.step_result(str(item["answer"])[:1500]))
            if item.get("comment"):
                st.caption(
                    f"The person's comment (shown to you only, never given to the assistant): {item['comment']}"
                )
            sentence = st.text_input(
                "Your rule for the assistant, in one sentence",
                key=f"rule_text_{item['id']}",
                placeholder="Do not end an answer with an offer of more help.",
            )
            keep = st.checkbox(
                "Also keep this question, to ask it again after a change",
                value=True,
                key=f"rule_keep_{item['id']}",
            )
            if st.button(
                "Approve this rule", key=f"rule_add_{item['id']}", icon=":material/check:"
            ):
                added, message = store.add_answer_rule(sentence, user.user_id, item["id"])
                if added:
                    if keep:
                        rater = store.get_profile(item["user_id"]) or {}
                        store.add_regression_question(
                            item["question"],
                            rater.get("department") or "All",
                            rater.get("role") or "analyst",
                            user.user_id,
                            item["id"],
                        )
                    st.session_state.rule_flash = message
                    st.rerun()
                else:
                    st.error(message)
    if not not_helpful and not rules:
        radar_ui.verdict(
            "info",
            "No rule yet",
            "When a person rates an answer 'Not helpful', it appears here and you can answer it with a rule.",
            label="Empty",
        )
    st.caption(
        "The kept questions are asked again after every change, to check that a fix did not break them."
    )

    events = store.audit_events()
    table = radar_ui.audit_frame(events)
    kinds = table["Kind"].value_counts().to_dict() if len(table) else {}
    st.subheader("Audit log")
    radar_ui.kpi_tiles(
        [
            {
                "label": "✕ Blocked",
                "value": kinds.get("✕ Blocked", 0),
                "caption": "requests the app refused",
                "tone": "urgent" if kinds.get("✕ Blocked") else "",
            },
            {
                "label": "⚠ To check",
                "value": kinds.get("⚠ Check", 0),
                "caption": "unverified numbers, limits, hidden personal data",
            },
            {
                "label": "✓ Done",
                "value": kinds.get("✓ Done", 0),
                "caption": "sent or saved after approval",
                "tone": "good" if kinds.get("✓ Done") else "",
            },
            {
                "label": "→ Hand-offs",
                "value": kinds.get("→ Hand-off", 0),
                "caption": "the supervisor to a specialist",
            },
        ]
    )
    show = st.radio(
        "Show",
        ["What needs a look (blocked and to check)", "Everything"],
        horizontal=True,
        key="audit_show",
    )
    if show.startswith("What needs") and len(table):
        table = table[table["Kind"].isin(["✕ Blocked", "⚠ Check"])]
    if len(table):
        st.dataframe(table, hide_index=True, width="stretch")
    else:
        radar_ui.verdict(
            "fine", "Nothing needs a look", "No request was blocked and nothing was flagged."
        )
if ctx.role == "analyst":
    st.info("Outbox and audit log are for managers, stewards and admins.")
