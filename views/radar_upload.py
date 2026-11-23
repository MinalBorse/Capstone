# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
views/radar_upload.py - Upload a file: a purchase-order CSV, an AI proposes the mapping, a person approves.
"""

import pandas as pd  # tables for display
import streamlit as st  # the front-end library

from app import memory  # the list of users (for admins), and the checkpointer
from radar import page as radar_page
from radar import store
from radar.intake import graph as intake_graph
from radar.intake import service as intake_service
from radar.intake.schema import FIELD_NAMES

user, ctx = radar_page.start(
    "Upload a File",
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
        except Exception as error:  # noqa: BLE001  no key, no internet: the page must still work
            st.warning(f"The AI is not available ({error}). Keyword matching is used instead.")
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
    with st.expander("Remembered mappings (the next file with the same headers needs no AI call)"):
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
