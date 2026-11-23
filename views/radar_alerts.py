# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
views/radar_alerts.py - Alerts: the daily rules, the alert list and the likely cause (a PIPELINE: no AI, no cost).
"""

from datetime import date  # the replay end date

import pandas as pd  # tables for display
import streamlit as st  # the front-end library

from radar import config, db, simulator, store
from radar import investigation_graph as graph_module
from radar import page as radar_page
from radar import tools as radar_tools
from radar import ui as radar_ui

user, ctx = radar_page.start(
    "Alerts",
    "Risks found by the daily rules, each with its likely cause. Opening an alert never sends anything.",
)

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

with st.expander("How well does the radar find problems? (backtest results)"):
    shown = False
    for name in ("dev", "heldout"):
        path = config.PROJECT_ROOT / "evaluation" / "results" / f"radar_{name}.md"
        if path.exists():
            st.markdown(path.read_text(encoding="utf-8"))
            shown = True
    if not shown:
        st.info("Run `uv run python evaluation/run_radar_backtest.py` to create the results.")
