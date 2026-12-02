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


def briefing_card_html(card: dict) -> str:
    """One line of the briefing as a card: the number large, the level in WORDS (never colour alone), the detail and the next step."""
    level = card["level"] if card["level"] in ("act", "watch", "fine") else "watch"
    detail = str(card["detail"])
    detail = detail[:1].upper() + detail[1:]
    return (
        f"<div class='rr-brief rr-brief-{level}'>"
        f"<div class='rr-brief-num'>{html.escape(str(card['value']))}</div>"
        "<div class='rr-brief-body'>"
        f"<div class='rr-brief-head'><span class='rr-brief-label'>{html.escape(str(card['label']))}</span>"
        f"<span class='rr-brief-level'>{html.escape(str(card['level_word']))}</span></div>"
        f"<div class='rr-brief-detail'>{html.escape(detail)}</div>"
        f"<div class='rr-brief-next'><b>Next step:</b> {html.escape(str(card['next_step']))}</div>"
        "</div></div>"
    )


VERDICT_SYMBOL = {"act": "!", "watch": "…", "fine": "✓", "info": "i"}
VERDICT_LABEL = {
    "act": "Act today",
    "watch": "Watch",
    "fine": "All clear",
    "info": "For information",
}


def verdict_html(
    level: str, title: str, detail: str = "", next_step: str = "", number=None, label: str = ""
) -> str:
    """ONE coloured card that says what a section found: a big number (or a symbol), the level in WORDS, a headline, the detail and the next step.

    The detail is shown as it is given (only <, > and & are escaped), so a sentence the page showed before is still on the page word for word."""
    level = level if level in VERDICT_SYMBOL else "info"
    big = VERDICT_SYMBOL[level] if number is None else str(number)
    parts = [
        f"<div class='rr-brief rr-brief-{level}'>",
        f"<div class='rr-brief-num'>{html.escape(big)}</div>",
        "<div class='rr-brief-body'>",
        f"<div class='rr-brief-head'><span class='rr-brief-label'>{html.escape(str(title))}</span>",
        f"<span class='rr-brief-level'>{html.escape(label or VERDICT_LABEL[level])}</span></div>",
    ]
    if detail:
        parts.append(f"<div class='rr-brief-detail'>{html.escape(str(detail), quote=False)}</div>")
    if next_step:
        parts.append(
            f"<div class='rr-brief-next'><b>Next step:</b> {html.escape(str(next_step))}</div>"
        )
    parts.append("</div></div>")
    return "".join(parts)


def verdict(
    level: str, title: str, detail: str = "", next_step: str = "", number=None, label: str = ""
) -> None:
    st.markdown(
        verdict_html(level, title, detail, next_step, number, label), unsafe_allow_html=True
    )


# The five causes the cause finder can name, in plain words, each with what a person would do next.
CAUSES = {
    "price_increase": (
        "The price went up",
        "Ask the vendor why the price rose and compare it with your price policy before the next order.",
    ),
    "vendor_slowdown": (
        "The vendor is delivering more slowly",
        "Chase the open orders of this vendor and ask for new delivery dates.",
    ),
    "bad_batch": (
        "A bad batch",
        "Hold the batch until quality has checked it, and raise it with its vendor.",
    ),
    "demand_surge": ("Demand rose", "Check the forecast and bring the next order forward."),
    "master_data_error": (
        "The planning data is wrong",
        "Correct the planned lead time in the master data: the vendor may not be late at all.",
    ),
}


def cause_name(code: str) -> str:
    return CAUSES.get(code, (str(code).replace("_", " ").capitalize(), ""))[0]


def cause_card(ranking: list[dict], confident: float = 0.5) -> dict:
    """What the cause finder concluded, as the arguments of a verdict card. Below the confidence it needs, it says that a person should look."""
    if not ranking:
        return {
            "level": "watch",
            "title": "No cause could be worked out",
            "detail": "None of the checks found anything.",
            "next_step": "Look at the numbers behind the alert yourself.",
            "number": "?",
            "label": "A person should look",
        }
    top = ranking[0]
    share = f"{float(top['confidence']):.0%}"
    if float(top["confidence"]) < confident:
        return {
            "level": "watch",
            "title": f"No clear cause (the strongest sign: {cause_name(top['cause']).lower()})",
            "detail": str(top.get("detail", "")),
            "next_step": "Do not act on this alone: look at the numbers behind the alert, or ask the vendor.",
            "number": share,
            "label": "A person should look",
        }
    return {
        "level": "info",
        "title": f"Most likely cause: {cause_name(top['cause'])}",
        "detail": str(top.get("detail", "")),
        "next_step": CAUSES.get(top["cause"], ("", "Look at the numbers behind the alert."))[1],
        "number": share,
        "label": "Confidence",
    }


def cause_frame(ranking: list[dict]) -> pd.DataFrame:
    """Every possible cause that was checked, the strongest first, in plain words; the confidence as a number from 0 to 100 for a bar."""
    rows = sorted(ranking, key=lambda r: float(r["confidence"]), reverse=True)
    return pd.DataFrame(
        {
            "Possible cause": [cause_name(r["cause"]) for r in rows],
            "Confidence": [round(float(r["confidence"]) * 100) for r in rows],
            "What the data shows": [str(r.get("detail", "")) for r in rows],
            "Checked by": [f"{str(r.get('specialist', '')).capitalize()} specialist" for r in rows],
        }
    )


def due_label(due, today) -> str:
    """How pressing a due date is, in WORDS: 'Urgent: due in 6 days'. Within a week is urgent, within two weeks is soon."""
    days = (pd.Timestamp(due).normalize() - pd.Timestamp(today).normalize()).days
    span = f"{abs(days)} day{'' if abs(days) == 1 else 's'}"
    if days < 0:
        return f"Overdue by {span}"
    if days == 0:
        return "Urgent: due today"
    return f"{'Urgent' if days <= 7 else 'Soon' if days <= 14 else 'Later'}: due in {span}"


def with_urgency(frame: pd.DataFrame, today, column: str = "Earliest due") -> pd.DataFrame:
    """The same table, the most pressing row first, with an 'Urgency' column in words in front."""
    if frame.empty or column not in frame.columns:
        return frame
    out = frame.copy()
    out.insert(0, "Urgency", [due_label(value, today) for value in out[column]])
    return out.iloc[pd.to_datetime(out[column]).argsort(kind="stable")].reset_index(drop=True)


def audit_kind(action: str) -> str:
    """What kind of event an audit line is, so the ones that need a look stand out."""
    text = str(action).lower()
    if any(word in text for word in ("blocked", "rejected", "refused")):
        return "✕ Blocked"
    if any(
        word in text
        for word in ("unverified", "limit", "redacted", "ignored", "hidden instruction")
    ):  # the last since 2026-12-02
        return "⚠ Check"
    if "delegated" in text:
        return "→ Hand-off"
    if any(word in text for word in ("sent", "saved", "approved", "loaded")):
        return "✓ Done"
    return "· Other"


def audit_frame(events: list[dict]) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "Kind": [audit_kind(e.get("action", "")) for e in events],
            "When": [str(e.get("ts", "")).replace("T", " ") for e in events],
            "Who": [e.get("user_id", "") for e in events],
            "What happened": [str(e.get("action", "")).capitalize() for e in events],
            "Detail": [e.get("detail", "") for e in events],
        }
    )


def feedback_frame(rows: list[dict]) -> pd.DataFrame:
    words = {"up": "▲ Helpful", "down": "▼ Not helpful"}
    return pd.DataFrame(
        {
            "Rating": [words.get(r.get("rating"), str(r.get("rating"))) for r in rows],
            "Question": [r.get("question", "") for r in rows],
            "Comment": [r.get("comment") or "" for r in rows],
            "Who": [r.get("user_id", "") for r in rows],
            "When": [str(r.get("created", "")).replace("T", " ") for r in rows],
        }
    )


FIELD_WORDS = {
    "po_id": "Purchase order number",
    "vendor_id": "Vendor",
    "plant_id": "Plant",
    "material_id": "Material",
    "order_date": "Order date",
    "qty_ordered": "Quantity ordered",
    "unit_price": "Unit price",
    "promised_date": "Promised delivery date",
    "goods_receipt_date": "Goods receipt date",
    "gr_posting_date": "Posting date of the receipt",
    "qty_received": "Quantity received",
}


def mapping_frame(mapping) -> pd.DataFrame:
    """A remembered column mapping as a table a person can read: the column in their file, and what the app takes it to mean."""
    if isinstance(mapping, str):
        import json

        try:
            mapping = json.loads(mapping)
        except ValueError:
            mapping = {}
    return pd.DataFrame(
        {
            "Column in your file": [str(column) for column in (mapping or {}).values()],
            "The app reads it as": [
                FIELD_WORDS.get(field, str(field).replace("_", " ").capitalize())
                for field in (mapping or {})
            ],
        }
    )


STEP_VERBS = {
    "get": "Looked up",
    "list": "Listed",
    "search": "Searched",
    "explain": "Explained",
    "estimate": "Estimated",
    "draft": "Drafted",
    "run": "Ran",
    "compare": "Compared",
    "investigate": "Investigated",
    "save": "Saved",
    "send": "Sent",
}


def step_title(tool: str) -> str:
    """A tool's technical name in plain words: 'ask_purchasing_specialist' -> 'Asked the purchasing specialist'."""
    words = str(tool).split("_")
    if words[0] == "ask" and words[-1] == "specialist":
        return f"Asked the {' '.join(words[1:-1])} specialist"
    if words[0] == "ask" and len(words) > 1:
        return f"Asked the {' '.join(words[1:])}"
    if words[0] in STEP_VERBS and len(words) > 1:
        return f"{STEP_VERBS[words[0]]} the {' '.join(words[1:])}"
    return "Used: " + " ".join(words)


def step_inputs(args: dict | None) -> list[str]:
    """What a step was given, one readable line per input (never a raw dictionary)."""
    return [
        f"**{str(name).replace('_', ' ').capitalize()}:** {value}".replace("$", "\\$")
        for name, value in (args or {}).items()
    ]


def step_result(result: str | None) -> str:
    """What came back, as text a person can read. A dollar sign is escaped so the page does not read it as a formula."""
    if result is None:
        return "*Waiting for your approval.*"
    # two spaces before a line break keep the break on the page: without them a draft e-mail ran together into one line
    return str(result).replace("$", "\\$").replace("\n", "  \n")


def plain_message(message: str) -> str:
    """A message that was written for the assistant, shown to a person: without the leading "ERROR:" and with a capital letter."""
    text = str(message).removeprefix("ERROR:").strip()
    return text[:1].upper() + text[1:]


def plain_problem(problem: str) -> str:
    """A problem with a file's columns, in the words of the page. The check names the fields by their codes, because the AI that
    proposes the columns needs those; a person reads "Unit price", not "unit_price"."""
    start = "Required fields are not mapped: "
    if not str(problem).startswith(start):
        return str(problem)
    codes = str(problem).removeprefix(start).rstrip(".").split(", ")
    words = [FIELD_WORDS.get(code, code.replace("_", " ").capitalize()) for code in codes]
    return "Needed and not found in the file: " + ", ".join(words) + "."


def plain_source(note: str) -> str:
    """Who matched the columns of a file, without the developer's note on which prompt was used."""
    return "the AI" if str(note).startswith("AI, prompt variant") else str(note)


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
