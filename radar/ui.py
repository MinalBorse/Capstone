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

from radar.charts import status as rate_status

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
        tone = {"urgent": " rr-kpi-urgent", "good": " rr-kpi-good"}.get(item.get("tone"), "")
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


def change_table(
    rows: pd.DataFrame, names: dict | None = None, who: str = "Vendor"
) -> pd.DataFrame:
    """The table under the 'What changed?' chart: one row per vendor or customer, the worst first. A symbol AND a word for the trend, and a marker when the change could be chance."""
    names = names or {}
    data = rows.sort_values("total_points")

    def trend(points: float) -> str:
        return "▼ Worse" if points <= -0.05 else "▲ Better" if points >= 0.05 else "– No change"

    reading = {
        "signal": "Likely real",
        "within noise": "⚠ Could be chance",
        "new or gone": "New or gone",
    }
    return pd.DataFrame(
        {
            "Trend": [trend(p) for p in data["total_points"]],
            who: [f"{e} {names[e]}" if e in names else str(e) for e in data["entity"]],
            "Change": data["total_points"].round(1).tolist(),
            "Own": data["performance_points"].round(1).tolist(),
            "Share": data["mix_points"].round(1).tolist(),
            "Before": (data["otif_before"] * 100).round(0).tolist(),
            "After": (data["otif_after"] * 100).round(0).tolist(),
            "Lines": [
                f"{int(b)} → {int(a)}"
                for b, a in zip(data["lines_before"], data["lines_after"], strict=True)
            ],
            "Reading": [reading.get(s, str(s)) for s in data["signal"]],
        }
    )


TONES = (
    "ok",
    "warn",
    "bad",
    "neutral",
)  # the only tones the factory pieces know: anything else becomes neutral


def _tone(value) -> str:
    return value if value in TONES else "neutral"


def tag_html(text: str) -> str:
    """A part number as a small dark plate with safety-yellow text (R06, V04, a line, an order). Escaped, like everything that goes into HTML."""
    return f"<span class='pl-tag'>{html.escape(str(text))}</span>"


def hazard_html() -> str:
    """The yellow and black hazard stripe above an urgent card. Decoration only: the word Urgent and the badge say it too."""
    return "<div class='pl-hazard' aria-hidden='true'></div>"


def lamps_html(items: list[dict]) -> str:
    """A row of andon lamps. Each item: label, state ('ok', 'warn' or 'bad') and word. The WORD is always shown, so colour is never the only signal."""
    lamps = [
        f"<span class='pl-lamp'><span class='pl-dot pl-d-{_tone(item.get('state'))}' aria-hidden='true'></span>"
        f"{html.escape(str(item['label']))} · {html.escape(str(item['word']))}</span>"
        for item in items
    ]
    return "<div class='pl-lamps'>" + "".join(lamps) + "</div>"


def flow_html(stations: list[dict]) -> str:
    """The material flow as stations joined by dashed links. Each station: label, optional tag, status (a word) and tone.
    A link takes the tone of the station BEFORE it, so a red link shows where the flow breaks."""
    parts = []
    for index, station in enumerate(stations):
        tone = _tone(station.get("tone"))
        tag = f" {tag_html(station['tag'])}" if station.get("tag") else ""
        parts.append(
            f"<div class='pl-station'><div class='pl-station-label'>{html.escape(str(station['label']))}{tag}</div>"
            f"<div class='pl-status pl-t-{tone}'>{html.escape(str(station['status']))}</div></div>"
        )
        if index < len(stations) - 1:
            parts.append(f"<div class='pl-link pl-l-{tone}' aria-hidden='true'></div>")
    return "<div class='pl-flow'>" + "".join(parts) + "</div>"


# Plain words for the table, as in the design (the database keeps the short codes).
ALERT_TYPE_LABELS = {
    "LEADTIME_DRIFT": "Lead time drift",
    "PRICE_JUMP": "Price jump",
    "SCRAP_SPIKE": "Scrap spike",
    "STOCK_COVER_BREACH": "Stock below safety",
    "MASTER_DATA_LEADTIME_GAP": "Master data gap",
    "CARRIER_DELAY": "Carrier slower",
    "FREIGHT_COST_JUMP": "Freight cost jump",
    "BACKLOG_AGE": "Customer backlog",
    "BREAKDOWN_SPIKE": "Line breaking down",
    "INSPECTION_OVERDUE": "Safety inspection overdue",
    "NEAR_MISS_SPIKE": "Near-miss cluster",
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
            "Applies to": [a["entity"] for a in rows],
            "Department": [a["department"] for a in rows],
            "First detected": [a["first_detected"] for a in rows],
            "Status": [a["status"].title() for a in rows],
            "Message": [a["message"] for a in rows],
        }
    )


def _negate(iso_date: str) -> str:
    """A sort key that puts later ISO dates first (so the newest alert comes first inside a severity)."""
    return "".join(chr(255 - ord(c)) for c in iso_date)


STATUS_CLASS = {
    "On target": "rr-s-good",
    "Close to target": "rr-s-warn",
    "Below target": "rr-s-bad",
    "No data": "rr-s-none",
}


def _percent(rate: float | None) -> str:
    return "no data" if rate is None or pd.isna(rate) else f"{rate:.0%}"


def delivery_tiles_html(items: list[dict]) -> str:
    """HTML for the delivery KPI tiles: a big number, a bar with a TARGET tick, a status WORD and the change since last period.

    Each item: label, rate (0..1 or None), target (0..1 or None), change (points vs the previous period, or None),
    previous_label (text), and for a plain count tile: value and caption instead of rate and target.
    Optional: help (a tooltip on the label) and show_target=False (draw the tick but do not repeat "target 95%").
    The status is a word (On target, Close to target, Below target) so that colour is never the only signal.
    """
    tiles = []
    for item in items:
        label = html.escape(str(item["label"]))
        tip = (  # a hover tooltip that explains the label in plain words
            f" title='{html.escape(str(item['help']), quote=True)}'" if item.get("help") else ""
        )
        if item.get("rate") is None and "value" in item:  # a plain count tile
            tiles.append(
                f"<div class='rr-kpi'><div class='rr-kpi-label'{tip}>{label}</div>"
                f"<div class='rr-kpi-value'>{html.escape(str(item['value']))}</div>"
                f"<div class='rr-kpi-caption'>{html.escape(str(item.get('caption', '')))}</div></div>"
            )
            continue
        rate, target = item.get("rate"), item.get("target")
        word = rate_status(rate, target) if target is not None else "No data"
        css = STATUS_CLASS[word]
        width = 0.0 if rate is None or pd.isna(rate) else max(0.0, min(1.0, float(rate))) * 100
        tick = (
            ""
            if target is None
            else f"<div class='rr-bar-target' style='left:{max(0.0, min(1.0, float(target))) * 100:.1f}%'></div>"
        )
        change = item.get("change")
        moved = ""
        if change is not None and not pd.isna(change):
            moved = (
                f" · {'up' if change > 0 else 'down' if change < 0 else 'unchanged'}"
                + ("" if change == 0 else f" {abs(change):.1f} points")
                + f" vs {html.escape(str(item.get('previous_label', 'the period before')))}"
            )
        goal = (  # say the target once (on the first tile): the tick on every bar still shows it
            "" if target is None or item.get("show_target") is False else f" · target {target:.0%}"
        )
        tiles.append(
            f"<div class='rr-kpi'><div class='rr-kpi-label'{tip}>{label}</div>"
            f"<div class='rr-kpi-value'>{_percent(rate)}</div>"
            f"<div class='rr-bar'><div class='rr-bar-fill {css}' style='width:{width:.1f}%'></div>{tick}</div>"
            f"<div class='rr-kpi-caption'><span class='rr-status {css}'>{html.escape(word)}</span>{html.escape(goal)}{moved}</div></div>"
        )
    return "<div class='rr-kpis'>" + "".join(tiles) + "</div>"


def delivery_tiles(items: list[dict]) -> None:
    """Draw the delivery KPI tiles."""
    st.markdown(delivery_tiles_html(items), unsafe_allow_html=True)
