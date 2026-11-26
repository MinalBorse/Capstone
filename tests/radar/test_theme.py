# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""The Radian theme: the right colours, enough contrast to read, safe HTML helpers, and tiles on the page."""

import tomllib
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from app import memory
from app.ui import styles
from radar import store
from radar import ui as radar_ui
from radar.alerts import Alert

ROOT = Path(__file__).resolve().parents[2]
THEME = tomllib.loads((ROOT / ".streamlit" / "config.toml").read_text(encoding="utf-8"))["theme"]
SIDEBAR = THEME["sidebar"]


def luminance(hex_colour: str) -> float:
    """WCAG relative luminance of a colour like '#623DF5'."""
    channels = [int(hex_colour[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    linear = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def contrast(a: str, b: str) -> float:
    """WCAG contrast ratio between two colours (1 to 21)."""
    high, low = sorted((luminance(a), luminance(b)), reverse=True)
    return (high + 0.05) / (low + 0.05)


def test_the_theme_is_radian_not_the_old_cobalt_and_navy():
    assert (
        THEME["primaryColor"] == "#623DF5"
        and THEME["backgroundColor"] == "#F7F7F8"
        and THEME["borderColor"] == "#DEE0E3"
    )
    assert (
        THEME["font"].startswith("Inter:") and SIDEBAR["backgroundColor"] == "#1F2830"
    )  # the FACTORY LOOK: dark steel (the Radian light sidebar is kept in config.radian_light.toml)
    assert SIDEBAR["backgroundColor"] != "#101826"  # and it is not the old Sprint 3 navy
    assert "#1F4FD1" not in styles.CSS and "#623DF5" in styles.CSS  # the CSS moved too


def test_the_old_look_is_kept_so_you_can_go_back():
    old = tomllib.loads((ROOT / ".streamlit" / "config.sprint3.toml").read_text(encoding="utf-8"))[
        "theme"
    ]
    assert old["primaryColor"] == "#1F4FD1" and old["sidebar"]["backgroundColor"] == "#101826"


@pytest.mark.parametrize(
    "name,foreground,background",
    [
        ("text on the page", THEME["textColor"], THEME["backgroundColor"]),
        ("text on a card", THEME["textColor"], THEME["secondaryBackgroundColor"]),
        ("white text on a violet button", "#FFFFFF", THEME["primaryColor"]),
        ("violet links on white", THEME["primaryColor"], "#FFFFFF"),
        ("secondary text on white", styles.MUTED, "#FFFFFF"),
        ("secondary text on the page", styles.MUTED, THEME["backgroundColor"]),
        ("sidebar text", SIDEBAR["textColor"], SIDEBAR["backgroundColor"]),
        ("sidebar links", SIDEBAR["primaryColor"], SIDEBAR["backgroundColor"]),
        ("part number on its plate", styles.YELLOW, styles.STEEL),
        ("banner title and brand line", "#0B4DA2", "#FFFFFF"),
        ("banner tagline", "#1F5FBF", "#FFFFFF"),
        ("banner text", "#3D4A5C", "#FFFFFF"),
        ("flow status: on track", "#067647", "#F7F7F8"),
        ("flow status: warning", "#B54708", "#F7F7F8"),
        ("flow status: broken", "#B42318", "#F7F7F8"),
        ("flow status: neutral", styles.MUTED, "#F7F7F8"),
        ("healthy pill", "#067647", "#ECFDF3"),
        ("warning pill", "#B54708", "#FFFAEB"),
        ("urgent number on a tile", "#B42318", "#FFFFFF"),
    ],
)
def test_every_colour_pair_meets_the_4_5_to_1_contrast_rule(name, foreground, background):
    assert contrast(foreground, background) >= 4.5, (
        f"{name}: {contrast(foreground, background):.2f}"
    )


def test_tiles_escape_their_text_and_mark_the_urgent_one():
    html_text = radar_ui.kpi_html(
        [
            {"label": "<script>x</script>", "value": 12, "caption": "a & b", "tone": "urgent"},
            {"label": "Warnings", "value": 3},
        ]
    )
    assert (
        "<script>" not in html_text and "&lt;script&gt;" in html_text and "a &amp; b" in html_text
    )
    assert (
        html_text.count("rr-kpi'") + html_text.count("rr-kpi ") == 2
        and "rr-kpi-urgent" in html_text
    )


def test_severity_badges_use_colour_and_a_word_and_never_the_raw_value():
    assert (
        radar_ui.severity_badge("urgent") == ":red-badge[Urgent]"
        and radar_ui.severity_badge("warn") == ":orange-badge[Warning]"
    )
    assert radar_ui.severity_badge("[evil]") == ":gray-badge[Other]"


def test_the_alerts_tab_shows_tiles_and_the_detail_card_when_alerts_exist():
    store.save_alerts(
        [
            Alert(
                alert_id="A1",
                alert_type="PRICE_JUMP",
                entity="V07|R10",
                department="Purchasing",
                severity="urgent",
                first_detected="2026-07-04",
                message="Price of R10 from V07 is 15% above the usual price.",
                evidence={"change_pct": 0.15},
            ),
            Alert(
                alert_id="A2",
                alert_type="LEADTIME_DRIFT",
                entity="V04|R06",
                department="Purchasing",
                severity="warn",
                first_detected="2026-04-19",
                message="Lead time of R06 from V04 rose by 4.8 days.",
                evidence={"recent_avg_days": 34.0},
            ),
        ]
    )
    memory.create_user("root", "Root", "secret12345", "admin")
    page = ROOT / "views" / "radar_alerts.py"
    at = AppTest.from_file(str(page), default_timeout=30)
    at.session_state["user_id"] = "root"
    at.run()
    assert not at.exception, at.exception
    markdown = " ".join(m.value for m in at.markdown)
    assert "rr-kpi" in markdown and "Alerts raised" in markdown and "50% of all alerts" in markdown
    assert ":red-badge[Urgent]" in markdown or ":orange-badge[Warning]" in markdown


# ---- the logo must be readable on the white sidebar (it was white text on navy before)
def _svg_colours(name: str) -> dict:
    import re

    svg = (ROOT / "assets" / name).read_text(encoding="utf-8")
    return {
        "stroke": set(re.findall(r'stroke="(#[0-9A-Fa-f]{6})"', svg)),
        "text": set(re.findall(r'<text[^>]*fill="(#[0-9A-Fa-f]{6})"', svg)),
    }


def test_the_logo_is_readable_on_the_steel_sidebar_and_the_icon_on_the_light_page():
    steel = SIDEBAR["backgroundColor"]
    logo = _svg_colours("logo_steel.svg")
    assert logo["text"] and all(
        contrast(c, steel) >= 4.5 for c in logo["text"]
    )  # the wordmark on the dark sidebar: normal text rule
    assert all(contrast(c, steel) >= 3.0 for c in logo["stroke"])  # its bars: 3:1 for graphics
    icon = _svg_colours(
        "icon.svg"
    )  # the small icon is shown when the sidebar is CLOSED, so it sits on the light page (found on the sign-in page on 2026-11-26)
    assert icon["stroke"] and all(
        contrast(c, THEME["backgroundColor"]) >= 3.0 for c in icon["stroke"]
    )
    light_logo = _svg_colours("logo.svg")  # kept for the light sidebar (config.radian_light.toml)
    assert light_logo["text"] and all(contrast(c, "#FFFFFF") >= 4.5 for c in light_logo["text"])
    old = _svg_colours("logo.sprint3.svg")
    assert old["text"] == {"#FFFFFF"}  # the Sprint 3 file is kept too


def test_the_alert_table_uses_plain_words_and_puts_urgent_first():
    alerts = [
        {
            "alert_id": "1",
            "alert_type": "PRICE_JUMP",
            "entity": "V07|R10",
            "department": "Purchasing",
            "severity": "warn",
            "first_detected": "2026-06-04",
            "status": "new",
            "message": "m1",
        },
        {
            "alert_id": "2",
            "alert_type": "STOCK_COVER_BREACH",
            "entity": "P1|R04",
            "department": "Logistics",
            "severity": "urgent",
            "first_detected": "2026-08-27",
            "status": "new",
            "message": "m2",
        },
        {
            "alert_id": "3",
            "alert_type": "STOCK_COVER_BREACH",
            "entity": "P1|R04",
            "department": "Logistics",
            "severity": "urgent",
            "first_detected": "2026-09-26",
            "status": "new",
            "message": "m3",
        },
    ]
    frame = radar_ui.alerts_frame(alerts)
    assert list(frame.columns) == [
        "Severity",
        "Alert",
        "Applies to",
        "Department",
        "First detected",
        "Status",
        "Message",
    ]
    assert frame["Severity"].tolist() == ["Urgent", "Urgent", "Warning"] and frame[
        "First detected"
    ].tolist()[:2] == ["2026-09-26", "2026-08-27"]
    assert (
        frame["Alert"].tolist() == ["Stock below safety", "Stock below safety", "Price jump"]
        and frame["Status"].tolist()[0] == "New"
    )
