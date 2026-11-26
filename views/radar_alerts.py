# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
views/radar_alerts.py - Alerts: the daily rules, the alert list and the likely cause (a PIPELINE: no AI, no cost).

What a person sees: the numbers first, then the list, then one alert in detail. Nothing here needs a date or a
command. The first time, one button runs the check. Admins can pick another day on the Admin page.
"""

import json  # evidence values that are lists or dictionaries

import pandas as pd  # tables for display
import streamlit as st  # the front-end library

from radar import alert_check, config, store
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
            "Find the likely cause",
            help="Three specialists look at the data at the same time. No AI cost.",
        ):
            _, graph = radar_tools._investigator(str(config.EBIKE_DB_PATH))  # the cached graph
            run = graph_module.investigate(graph, alert)
            st.write(run["summary"])
            st.dataframe(pd.DataFrame(run["ranking"]), hide_index=True, width="stretch")
