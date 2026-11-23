# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
radar/ui.py - small visual pieces of the Risk Radar page, taken from the design canvas.

WHY A SEPARATE FILE: the Sprint 3 helpers (app/ui/components.py) are shared by every page and stay as they are.
These pieces only the radar uses: summary tiles and severity badges.

SAFETY: every value that goes into HTML passes through html.escape(), so text like "<script>" is SHOWN, never RUN.
"""

import html

import pandas as pd
import streamlit as st

# Streamlit draws ":red-badge[text]" as a small coloured pill. Colour AND word both say the severity.
SEVERITY_BADGE = {
    "urgent": ":red-badge[Urgent]",
    "warn": ":orange-badge[Warning]",
    "info": ":blue-badge[Info]",
}


def severity_badge(severity: str) -> str:
    """The badge markup for a severity. Unknown values get a grey 'Other' (never the raw text)."""
    return SEVERITY_BADGE.get(severity, ":gray-badge[Other]")


def kpi_html(items: list[dict]) -> str:
    """HTML for a row of summary tiles. Each item: label, value, optional caption, optional tone ('urgent')."""
    tiles = []
    for item in items:
        tone = " rr-kpi-urgent" if item.get("tone") == "urgent" else ""
        tiles.append(
            f"<div class='rr-kpi{tone}'>"
            f"<div class='rr-kpi-label'>{html.escape(str(item['label']))}</div>"
            f"<div class='rr-kpi-value'>{html.escape(str(item['value']))}</div>"
            f"<div class='rr-kpi-caption'>{html.escape(str(item.get('caption', '')))}</div>"
            "</div>"
        )
    return "<div class='rr-kpis'>" + "".join(tiles) + "</div>"


def kpi_tiles(items: list[dict]) -> None:
    """Draw the summary tiles."""
    st.markdown(kpi_html(items), unsafe_allow_html=True)


# Plain words for the table, as in the design (the database keeps the short codes).
ALERT_TYPE_LABELS = {
    "LEADTIME_DRIFT": "Lead time drift",
    "PRICE_JUMP": "Price jump",
    "SCRAP_SPIKE": "Scrap spike",
    "STOCK_COVER_BREACH": "Stock below safety",
    "MASTER_DATA_LEADTIME_GAP": "Master data gap",
}
SEVERITY_LABELS = {"urgent": "Urgent", "warn": "Warning", "info": "Info"}


def alerts_frame(alerts: list[dict]) -> pd.DataFrame:
    """The alert table with plain-word headings and values, newest first within each severity."""
    order = {"urgent": 0, "warn": 1, "info": 2}
    rows = sorted(alerts, key=lambda a: (order.get(a["severity"], 3), _negate(a["first_detected"])))
    return pd.DataFrame(
        {
            "Severity": [SEVERITY_LABELS.get(a["severity"], "Other") for a in rows],
            "Alert": [
                ALERT_TYPE_LABELS.get(a["alert_type"], a["alert_type"].replace("_", " ").title())
                for a in rows
            ],
            "Entity": [a["entity"] for a in rows],
            "Department": [a["department"] for a in rows],
            "First detected": [a["first_detected"] for a in rows],
            "Status": [a["status"].title() for a in rows],
            "Message": [a["message"] for a in rows],
        }
    )


def _negate(iso_date: str) -> str:
    """A sort key that puts later ISO dates first (so the newest alert comes first inside a severity)."""
    return "".join(chr(255 - ord(c)) for c in iso_date)
