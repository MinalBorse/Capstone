# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
views/radar_upload.py - Upload a file: a purchase-order CSV, an AI proposes the mapping, a person approves.
"""

import pandas as pd  # tables for display
import streamlit as st  # the front-end library

from app import memory  # the list of users (for admins), and the checkpointer
from radar import page as radar_page
from radar import store
from radar import ui as radar_ui
from radar.intake import graph as intake_graph
from radar.intake import service as intake_service
from radar.intake.schema import FIELD_NAMES

user, ctx = radar_page.start(
    "Upload a file",
    "Drop a purchase-order export (CSV). The AI proposes which column is which. You check it before anything is loaded.",
)

NO_FIELD = "(none)"  # the choice "this column maps to no field"


def build_intake(use_ai: bool):
    """The intake graph, with the real AI if wanted and available, else with keyword matching only."""
    llm = None
    if use_ai:
        try:
            from app.llm import get_llm  # the same model and settings as the rest of the app

            llm = get_llm()
        except Exception:  # noqa: BLE001  no key, no internet: the page must still work
            st.warning("The AI isn't available right now, so a simpler method matches the columns.")
    return intake_graph.build_intake_graph(llm=llm, checkpointer=memory.get_checkpointer())


if ctx.department not in ("Purchasing", "All"):
    st.info("Purchase-order files are handled by the Purchasing department and admins.")
else:
    st.markdown(
        "Drop a purchase-order export from your ERP (CSV). The AI proposes which column is which, **you check it**, "
        "and only then are the radar's two purchase-order rules run on it. The AI sees only column names and a few "
        "masked sample values, never the whole file."
    )
    uploaded = st.file_uploader("Purchase-order export (CSV)", type=["csv"], key="intake_file")
    use_ai = st.checkbox("Use the AI for the mapping (otherwise keyword matching only)", value=True)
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
            f"{review['info']['rows']:,} rows and {review['info']['columns']} columns "
            f"(read as {review['info']['encoding']}, columns separated by '{review['info']['delimiter']}'). "
            f"Columns matched by: {radar_ui.plain_source(review['ai_note'])}."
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
            st.warning(radar_ui.plain_problem(problem))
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
                f"Checks run: {', '.join(radar_ui.ALERT_TYPE_LABELS.get(r, r) for r in result['rules_run'])}. "
                f"Alerts raised: {len(result['alerts'])}."
            )
            if result["alerts"]:
                new_alerts = pd.DataFrame(result["alerts"])[
                    ["first_detected", "severity", "alert_type", "entity", "message"]
                ]
                new_alerts["severity"] = new_alerts["severity"].map(
                    lambda v: radar_ui.SEVERITY_LABELS.get(v, v)
                )
                new_alerts["alert_type"] = new_alerts["alert_type"].map(
                    lambda v: radar_ui.ALERT_TYPE_LABELS.get(v, v)
                )
                st.dataframe(
                    new_alerts.rename(
                        columns={
                            "first_detected": "First detected",
                            "severity": "Severity",
                            "alert_type": "Alert",
                            "entity": "Applies to",
                            "message": "Message",
                        }
                    ),
                    hide_index=True,
                    width="stretch",
                )
            st.caption(
                "These alerts also appear on the Alerts page and can be e-mailed like the factory alerts. A likely cause cannot be worked out for them: the cause finder reads the factory's own data, and the rows of a loaded file are not kept."
            )
        elif result["status"] == "needs_date_decision":
            st.error(result["error"] + " Choose day first or month first and approve again.")
        elif result["status"] == "needs_fix":
            st.error(
                "The mapping is incomplete: "
                + " ".join(radar_ui.plain_problem(p) for p in result["validation"]["problems"])
            )
        else:
            st.error(result.get("error") or "The file was not loaded.")
    # LOADED FILES THAT RAISED ALERTS (a file that raised none is not listed: there is nothing of it to remove). A loaded file raises alerts that stay on the Alerts page. After a trial or a demo they can be removed again
    # here; otherwise the same problem can stand twice, once from the factory's data and once from the file (seen on 2026-12-01).
    earlier_files = store.list_uploads()
    with st.expander(
        f"Loaded files that raised alerts ({len(earlier_files)})", icon=":material/folder_open:"
    ):
        if not earlier_files:
            st.caption("No loaded file has alerts on the Alerts page.")
        may_remove = ctx.role in ("steward", "admin")
        for item in earlier_files:
            count = item["alerts"]
            st.markdown(
                f"**{item['tag']}** · {count} alert{'' if count == 1 else 's'} · loaded {item['last'][:10]}"
            )
            if not may_remove:
                st.caption("A steward or an admin can remove these alerts.")
                continue
            sure = st.checkbox(
                f"Yes, remove the {count} alert{'' if count == 1 else 's'} of this file",
                key=f"sure_{item['tag']}",
            )
            if st.button(
                "Remove these alerts",
                key=f"remove_{item['tag']}",
                icon=":material/delete:",
                disabled=not sure,
            ):
                store.remove_upload(item["tag"], user.user_id)
                st.rerun()
        if earlier_files:
            st.caption(
                "Only the alerts of the file are removed. The factory's own alerts stay, and so does every e-mail that was already sent."
            )
    with st.expander("Remembered mappings (the next file with the same headers needs no AI call)"):
        remembered = store.list_mappings()
        if not remembered:
            st.caption(
                "Nothing remembered yet. An approved mapping is remembered per set of column headers."
            )
        for number, item in enumerate(remembered, start=1):
            st.markdown(
                f"**Mapping {number}** · approved by {item['approved_by']} · used {item['uses']} time{'' if item['uses'] == 1 else 's'}"
            )
            st.dataframe(radar_ui.mapping_frame(item["mapping"]), hide_index=True, width="stretch")
            st.caption(f"Recognised by the column headers of the file (id `{item['signature']}`).")
            if st.button(
                "Forget this mapping", key=f"forget_{item['signature']}", icon=":material/delete:"
            ):
                store.forget_mapping(item["signature"])
                st.rerun()
