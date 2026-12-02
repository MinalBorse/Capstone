# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
views/radar_alerts.py - Alerts: the daily rules, the alert list and the likely cause (a PIPELINE: no AI, no cost).

What a person sees: the numbers first, then the list, then one alert in detail. Nothing here needs a date or a
command. The first time, one button runs the check. Admins can pick another day on the Admin page.
"""

import json  # evidence values that are lists or dictionaries

import pandas as pd  # tables for display
import streamlit as st  # the front-end library

from radar import alert_check, case_memory, config, store, writeups
from radar import investigation_graph as graph_module
from radar import page as radar_page
from radar import tools as radar_tools
from radar import ui as radar_ui

user, ctx = radar_page.start(
    "Alerts",
    "Risks found by the daily rules, each with its likely cause. Opening an alert never sends anything.",
)

if flash := st.session_state.pop(
    "radar_flash", None
):  # a message left by the button on the last run
    st.success(flash)


def run_the_check() -> None:
    """The one button. Keeps a message for the next run, then redraws the page with the alerts."""
    with st.spinner("Checking the factory data. This takes about 20 seconds."):
        found, new = alert_check.run_checks(alert_check.DEFAULT_CHECK_UNTIL)
    st.session_state["radar_flash"] = f"Check finished: {found} alerts found, {new} of them new."
    st.rerun()


alerts = store.list_alerts(ctx.department)  # only this user's department (admins: all)
if not alerts:
    st.info(
        "No alerts yet. The radar hasn't looked at the factory data. It goes through it day by day, "
        "using only what was known on each day."
    )
    if st.button("Check the factory data", type="primary"):
        run_the_check()
else:
    urgent = sum(1 for a in alerts if a["severity"] == "urgent")
    until = alert_check.checked_until() or max(a["first_detected"] for a in alerts)
    note, again = st.columns([4, 1], vertical_alignment="center")
    note.caption(f"Based on factory data up to {until}.")
    if until != config.SIM_TODAY:
        # The alert check stops at its own day (the end of April unless an admin picks another); the briefing and the desks
        # start from the practice factory's today. Without this line the two looked like a fault (the author asked on 2026-12-01).
        note.caption(
            f"The other pages start from {config.SIM_TODAY}. An admin can check the alerts up to another day on the Admin page, under Radar checks."
        )
    if again.button("Check again", help="Runs the daily rules over the factory data once more."):
        run_the_check()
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

    def describe(alert: dict) -> str:
        """One readable line per alert for the picker (not an internal ID)."""
        word = radar_ui.SEVERITY_LABELS.get(alert["severity"], "Other")  # words, never colour alone
        text = alert["message"].replace("\n", " ")
        return f"{word} · {alert['first_detected']} · {text[:70]}{'…' if len(text) > 70 else ''}"

    labels = {a["alert_id"]: describe(a) for a in alerts}
    chosen_id = st.selectbox(
        "Look at one alert", list(labels), format_func=lambda alert_id: labels[alert_id]
    )
    alert = store.get_alert(chosen_id)
    if alert["severity"] == "urgent":  # the hazard stripe is only for the urgent ones
        st.markdown(radar_ui.hazard_html(), unsafe_allow_html=True)
    with st.container(border=True):  # the detail card from the design
        st.markdown(
            f"{radar_ui.severity_badge(alert['severity'])} {alert['department']} · first detected {alert['first_detected']}"
        )
        st.markdown(f"**{alert['message']}**".replace("$", "\\$"))
        st.markdown("Applies to " + radar_ui.tag_html(alert["entity"]), unsafe_allow_html=True)
        with st.expander("The numbers behind it"):
            st.dataframe(
                pd.DataFrame(
                    [
                        {
                            "What": str(name).replace("_", " "),
                            "Value": value
                            if isinstance(value, (str, int, float))
                            else json.dumps(value, default=str),
                        }
                        for name, value in alert["evidence"].items()
                    ]
                ).astype(str),
                hide_index=True,
                width="stretch",
            )
        if st.button(
            "Seen before? Find similar past alerts",
            help="A search by meaning over the earlier alerts of your department. It runs on this computer.",
            icon=":material/history:",
        ):
            if not case_memory.available():
                st.info(
                    "The search by meaning is not installed on this computer. Ask your admin.",
                    icon=":material/info:",
                )
            else:
                try:
                    everything = store.list_alerts()
                    if case_memory.count() != len(everything):
                        case_memory.rebuild(everything)
                    earlier = case_memory.search(
                        case_memory.case_text(alert),
                        ctx.department,
                        before=str(alert["first_detected"]),
                        exclude_id=alert["alert_id"],
                    )
                except Exception as error:  # noqa: BLE001  the search needs a model on this computer: if it cannot load, say so
                    earlier = None
                    st.warning(
                        f"The search by meaning could not run ({type(error).__name__}). The first use downloads the model and needs the internet once.",
                        icon=":material/warning:",
                    )
                if earlier:
                    radar_ui.verdict(
                        "info",
                        f"{'An earlier alert means' if len(earlier) == 1 else 'Earlier alerts mean'} the same",
                        f"The closest: {earlier[0]['first_detected']}, {earlier[0]['message']}",
                        "Open the earlier alert to see what its cause was.",
                        number=len(earlier),
                        label="Seen before",
                    )
                    st.dataframe(
                        pd.DataFrame(
                            [
                                {
                                    "First detected": hit["first_detected"],
                                    "Alert": hit["message"],
                                    "Applies to": hit["entity"],
                                    "How close": round(hit["similarity"] * 100),
                                }
                                for hit in earlier
                            ]
                        ),
                        hide_index=True,
                        width="stretch",
                        column_config={
                            "How close": st.column_config.ProgressColumn(
                                "How close", min_value=0, max_value=100, format="%d%%"
                            )
                        },
                    )
                    st.caption(
                        "Found by meaning, not by matching words. It finds past cases; it proves nothing about a cause."
                    )
                elif earlier is not None:
                    radar_ui.verdict(
                        "fine",
                        "Nothing like this was seen before",
                        "No earlier alert of your department means the same.",
                        label="New",
                    )
        # what this alert means for the person reading it (added 2026-12-02): code collects, the AI writes, code checks every number
        reader = writeups.reader_for(ctx) or writeups.READERS.get(alert["department"], "buyer")
        if st.button(
            f"Explain what this means for a {reader}",
            key=f"explain_{alert['alert_id']}",
            help="The AI explains the alert in plain words for you. Code checks every number against the alert.",
        ):
            explain_facts = writeups.alert_facts(
                alert, reader, st.session_state.get(f"cause_of_{alert['alert_id']}")
            )
            with st.spinner("Writing..."):
                writeups.show(
                    st,
                    writeups.for_person(ctx, explain_facts, writeups.model_or_none()),
                    explain_facts,
                )
        if radar_tools.from_a_loaded_file(alert):
            st.info(radar_tools.NO_CAUSE_FOR_A_LOADED_FILE, icon=":material/info:")
        elif st.button(
            "Find the likely cause",
            help="Three specialists look at the data at the same time. No AI cost.",
        ):
            _, graph = radar_tools._investigator(str(config.EBIKE_DB_PATH))  # the cached graph
            run = graph_module.investigate(graph, alert)
            card = radar_ui.cause_card(run["ranking"], graph_module.CONFIDENT)
            st.session_state[f"cause_of_{alert['alert_id']}"] = (
                f"{card['title']} ({card['number']} confidence). {card['detail']}".strip()
            )
            radar_ui.verdict(**radar_ui.cause_card(run["ranking"], graph_module.CONFIDENT))
            st.caption("Every possible cause that was checked, the strongest first")
            st.dataframe(
                radar_ui.cause_frame(run["ranking"]),
                hide_index=True,
                width="stretch",
                column_config={
                    "Confidence": st.column_config.ProgressColumn(
                        "Confidence", min_value=0, max_value=100, format="%d%%"
                    )
                },
            )
            st.caption(f"In the cause finder's own words: {run['summary']}")
