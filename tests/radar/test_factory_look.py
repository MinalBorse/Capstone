# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""The FACTORY LOOK (2026-11-26, from the design canvas): the plant header band, lamps, hazard stripe, part tags, the material flow, the steel sidebar and the way back."""

import re
import tomllib
from datetime import date
from pathlib import Path

from streamlit.testing.v1 import AppTest

from app import memory
from app.ui import components, styles
from radar import store
from radar import ui as radar_ui
from radar.alerts import Alert

ROOT = Path(__file__).resolve().parents[2]


def captured(monkeypatch, function, *args, **kwargs) -> str:
    seen = []
    monkeypatch.setattr(components.st, "markdown", lambda text, **kw: seen.append(text))
    function(*args, **kwargs)
    return " ".join(seen)


def test_every_page_header_is_the_plant_band_and_its_text_is_escaped(monkeypatch):
    text = captured(
        monkeypatch, components.page_header, "<script>x</script>", "a & b", eyebrow="Risk <Radar>"
    )
    assert (
        "pl-band" in text and "<svg aria-hidden='true'" in text and "<h1>" in text
    )  # the band, the decorative skyline, a real heading
    assert (
        "<script>" not in text
        and "&lt;script&gt;" in text
        and "a &amp; b" in text
        and "Risk &lt;Radar&gt;" in text
    )
    assert "ih-header" in text  # the old class is still inside the band


def test_the_skyline_is_fixed_text_with_no_script_and_no_outside_address():
    svg = components.BAND_SVG.lower()
    assert "<script" not in svg and "http" not in svg and "href" not in svg and "onload" not in svg


def test_a_part_tag_and_the_hazard_stripe_are_safe_decoration():
    assert radar_ui.tag_html("<b>R06</b>") == "<span class='pl-tag'>&lt;b&gt;R06&lt;/b&gt;</span>"
    assert (
        "aria-hidden='true'" in radar_ui.hazard_html()
    )  # the word Urgent and the badge carry the meaning


def test_a_lamp_always_shows_its_word_and_an_unknown_state_is_grey_not_invisible():
    html_text = radar_ui.lamps_html(
        [
            {"label": "Line 1", "state": "ok", "word": "No unusual downtime"},
            {"label": "Line 2", "state": "bad", "word": "Breaking down far more than usual"},
            {"label": "<x>", "state": "[evil]", "word": "a & b"},
        ]
    )
    assert (
        "Line 1 · No unusual downtime" in html_text
        and "Line 2 · Breaking down far more than usual" in html_text
    )  # colour is never the only signal
    assert (
        "pl-d-ok" in html_text
        and "pl-d-bad" in html_text
        and "pl-d-neutral" in html_text
        and "[evil]" not in html_text
    )
    assert "&lt;x&gt; · a &amp; b" in html_text


def test_the_flow_links_take_the_tone_of_the_station_before_and_unknown_tones_are_neutral():
    html_text = radar_ui.flow_html(
        [
            {"label": "Stock of", "tag": "R06", "status": "Short by 140", "tone": "bad"},
            {
                "label": "Production order",
                "tag": "<o>",
                "status": "Starts 2026-03-19",
                "tone": "[evil]",
            },
            {"label": "Finished product", "status": "400 pieces"},
        ]
    )
    assert (
        html_text.count("pl-station'") == 3 and html_text.count("pl-link") == 2
    )  # three stations, two links
    assert (
        "pl-link pl-l-bad" in html_text
        and "pl-link pl-l-neutral" in html_text
        and "[evil]" not in html_text
    )
    assert (
        "pl-t-bad" in html_text and "&lt;o&gt;" in html_text and "Short by 140" in html_text
    )  # a status is always a word


def test_every_class_the_factory_pieces_use_is_defined_in_the_stylesheet():
    emitted = " ".join(
        [
            radar_ui.tag_html("x"),
            radar_ui.hazard_html(),
            radar_ui.lamps_html(
                [{"label": "l", "state": s, "word": "w"} for s in ("ok", "warn", "bad", "other")]
            ),
            radar_ui.flow_html(
                [{"label": "l", "status": "s", "tone": t} for t in ("ok", "warn", "bad", "neutral")]
            ),
            components.BAND_SVG,
        ]
    )
    for name in set(re.findall(r"pl-[a-z-]+", emitted)):
        assert f".{name}" in styles.FACTORY_CSS, name


def test_the_steel_sidebar_is_set_and_the_light_one_is_kept_to_go_back():
    now = tomllib.loads((ROOT / ".streamlit" / "config.toml").read_text(encoding="utf-8"))["theme"]
    light = tomllib.loads(
        (ROOT / ".streamlit" / "config.radian_light.toml").read_text(encoding="utf-8")
    )["theme"]
    assert (
        now["sidebar"]["backgroundColor"] == "#1F2830"
        and light["sidebar"]["backgroundColor"] == "#FFFFFF"
    )
    assert now["primaryColor"] == light["primaryColor"] == "#623DF5"  # the main area did not change
    entry = (ROOT / "streamlit_app.py").read_text(encoding="utf-8")
    assert (
        "logo_steel.svg" in entry and "icon_steel.svg" in entry
    )  # a light wordmark on the dark sidebar


def alert(severity: str) -> Alert:
    return Alert(
        alert_id="A1",
        alert_type="PRICE_JUMP",
        entity="V07|R10",
        department="Purchasing",
        severity=severity,
        first_detected="2026-07-04",
        message="Price of R10 from V07 is 15% above the usual price.",
        evidence={"change_pct": 0.15},
    )


def alerts_page_markdown(severity: str) -> str:
    store.save_alerts([alert(severity)])
    memory.create_user("root", "Root", "secret12345", "admin")
    at = AppTest.from_file(str(ROOT / "views" / "radar_alerts.py"), default_timeout=30)
    at.session_state["user_id"] = "root"
    at.run()
    assert not at.exception, at.exception
    return " ".join(m.value for m in at.markdown)


def test_only_an_urgent_alert_gets_the_hazard_stripe_and_every_alert_shows_its_part_tag():
    urgent = alerts_page_markdown("urgent")
    assert "pl-hazard" in urgent and "pl-tag'>V07|R10<" in urgent and "pl-band" in urgent
    # the stripe is decoration: the severity badge says it in words


def test_a_warning_alert_gets_no_hazard_stripe():
    warning = alerts_page_markdown("warn")
    assert "pl-hazard" not in warning and "pl-tag'>V07|R10<" in warning


def production_markdown(day: date) -> str:
    memory.create_user("root", "Root", "secret12345", "admin")
    at = AppTest.from_file(str(ROOT / "views" / "radar_production.py"), default_timeout=60)
    at.session_state["user_id"] = "root"
    at.session_state["desk_day"] = day
    at.run()
    assert not at.exception, at.exception
    return " ".join(m.value for m in at.markdown)


def test_the_production_desk_shows_the_material_flow_when_an_order_is_short_and_the_line_lamps_with_words():
    short_day = production_markdown(date(2026, 3, 16))  # one order is short on this day
    assert "pl-flow" in short_day and "Short by" in short_day and "pl-link pl-l-bad" in short_day
    assert "pl-lamps" in short_day
    assert (
        " · No unusual downtime" in short_day or "Breaking down" in short_day
    )  # every lamp has its word
    assert "pl-band" in short_day


def test_the_production_desk_draws_no_flow_on_a_day_without_a_short_order():
    quiet_day = production_markdown(
        date(2026, 9, 30)
    )  # no order is planned to start in the next 7 days
    assert "pl-flow" not in quiet_day and "pl-lamps" in quiet_day


def test_the_band_leaves_room_under_the_text_so_the_conveyor_never_runs_behind_it():
    """Found on 2026-11-26 in a screenshot of the real app: the yellow parts of the belt ran behind the second line of the subtitle."""
    rule = re.search(r"\.pl-band \{[^}]*\}", styles.FACTORY_CSS).group(0)
    bottom = re.search(r"padding: ([\d.]+)rem ([\d.]+)rem ([\d.]+)rem", rule).group(3)
    assert float(bottom) >= 3.0 and "min-height: 150px" in rule
