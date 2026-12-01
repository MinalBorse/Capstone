# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
Four changes that the author's manual test of 2026-12-01 led to:
1. no cause is worked out for an alert that a loaded file raised (the cause finder reads the factory's own data, not the file)
2. the vendor names in the "Who is worst?" chart are shown in full
3. the Alerts page says when its day is not the day of the other pages
4. the team test and the AI judge work on throwaway records, not on the app's own
"""

from datetime import date
from pathlib import Path

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from app import memory
from radar import alert_check, charts, config, store, tools
from radar.alerts import Alert
from radar.context import RadarContext

ROOT = Path(__file__).resolve().parents[2]
STEWARD = RadarContext("maria", "Maria", "steward", "Purchasing")
needs_data = pytest.mark.skipif(
    not config.EBIKE_DB_PATH.exists(), reason="the practice data has not been generated"
)


def price_alert(alert_id: str) -> Alert:
    return Alert(
        alert_id=alert_id,
        alert_type="PRICE_JUMP",
        entity="V07|R10",
        department="Purchasing",
        severity="warn",
        first_detected="2026-07-04",
        message="Price of R10 from V07 is 14% above the usual price.",
        evidence={"vendor_id": "V07", "material_id": "R10", "change_pct": 0.141},
    )


def alerts_page() -> AppTest:
    memory.create_user("maria", "Maria", "secret12345", "analyst")
    store.set_profile("maria", "Purchasing", "steward")
    at = AppTest.from_file(str(ROOT / "views" / "radar_alerts.py"), default_timeout=60)
    at.session_state["user_id"] = "maria"
    at.run()
    assert not at.exception, at.exception
    return at


# ---------------------------------------------------------------- 1. no cause for an alert from a loaded file
def test_an_alert_is_known_to_come_from_a_loaded_file_by_its_name():
    assert tools.from_a_loaded_file({"alert_id": "UPLOAD-a87874cc:PRICE_JUMP:V07|R10:2026-07-04"})
    assert not tools.from_a_loaded_file(
        {"alert_id": "PRICE_JUMP:V07|R10:2026-07-04"}
    ) and not tools.from_a_loaded_file({})


@needs_data
def test_the_assistant_is_told_that_no_cause_can_be_worked_out_for_a_loaded_files_alert_and_still_finds_one_for_the_factorys():
    """Found on 2026-12-01: for one alert the answer said 14% (the alert, from the file) and 15% (the cause finder, from the factory's data)."""
    store.save_alerts(
        [
            price_alert("UPLOAD-a87874cc:PRICE_JUMP:V07|R10:2026-07-04"),
            price_alert("PRICE_JUMP:V07|R10:2026-07-04"),
        ]
    )
    from_file = tools.investigate_alert_impl(
        STEWARD, "UPLOAD-a87874cc:PRICE_JUMP:V07|R10:2026-07-04"
    )
    assert (
        from_file == tools.NO_CAUSE_FOR_A_LOADED_FILE
        and "the rows of a loaded file are not kept" in from_file
    )
    from_factory = tools.investigate_alert_impl(STEWARD, "PRICE_JUMP:V07|R10:2026-07-04")
    assert (
        "price_increase" in from_factory and from_factory != from_file
    )  # the factory's own alert is investigated as before


def test_the_alerts_page_offers_no_cause_button_for_a_loaded_files_alert_and_says_why():
    store.save_alerts([price_alert("UPLOAD-a87874cc:PRICE_JUMP:V07|R10:2026-07-04")])
    at = alerts_page()
    assert not [b for b in at.button if b.label == "Find the likely cause"]
    assert any("No cause can be worked out for this alert" in i.value for i in at.info)


def test_the_alerts_page_still_offers_the_cause_button_for_the_factorys_own_alert():
    store.save_alerts([price_alert("PRICE_JUMP:V07|R10:2026-07-04")])
    at = alerts_page()
    assert [b for b in at.button if b.label == "Find the likely cause"]
    assert not any("No cause can be worked out" in i.value for i in at.info)


def test_the_upload_page_no_longer_promises_that_such_alerts_can_be_investigated():
    page = (ROOT / "views" / "radar_upload.py").read_text(encoding="utf-8")
    assert "can be investigated and e-mailed like the factory alerts" not in page
    assert "A likely cause cannot be worked out for them" in page


# ---------------------------------------------------------------- 2. the names in the chart
def test_the_who_is_worst_chart_shows_the_names_in_full():
    table = pd.DataFrame(
        {
            "entity": ["V04"],
            "otif": [0.0],
            "cts": [0.0],
            "vc": [1.0],
            "lines": [10],
            "small": [False],
        }
    )
    spec = charts.entity_chart(table, 0.95, {"V04": "Vendor 04 Cells and a long name"}).to_dict()
    limits = [
        layer["encoding"]["y"]["axis"]["labelLimit"]
        for layer in spec.get("layer", [spec])
        if "axis" in layer.get("encoding", {}).get("y", {})
    ]
    assert limits and min(limits) >= 300  # the default cuts a name after about 25 characters
    # Seen in a browser on the same day: with a total height the rows were so narrow that every second name was dropped. A fixed step per row keeps them all.
    assert spec["height"] == {"step": 30}
    overlaps = [
        layer["encoding"]["y"]["axis"].get("labelOverlap")
        for layer in spec.get("layer", [spec])
        if "axis" in layer.get("encoding", {}).get("y", {})
    ]
    assert overlaps and all(value is False for value in overlaps)


# ---------------------------------------------------------------- 3. the two days
def test_the_alerts_page_says_when_its_day_is_not_the_day_of_the_other_pages():
    store.save_alerts([price_alert("PRICE_JUMP:V07|R10:2026-07-04")])
    memory.set_setting(alert_check.SETTING_KEY, "2026-04-30")
    words = " ".join(c.value for c in alerts_page().caption)
    assert "Based on factory data up to 2026-04-30." in words
    assert (
        f"The other pages start from {config.SIM_TODAY}." in words
        and "on the Admin page, under Radar checks" in words
    )


def test_the_alerts_page_says_nothing_extra_when_both_days_are_the_same():
    store.save_alerts([price_alert("PRICE_JUMP:V07|R10:2026-07-04")])
    memory.set_setting(alert_check.SETTING_KEY, config.SIM_TODAY)
    words = " ".join(c.value for c in alerts_page().caption)
    assert (
        f"Based on factory data up to {config.SIM_TODAY}." in words
        and "The other pages start from" not in words
    )


# ---------------------------------------------------------------- 4. evaluations on throwaway records
@needs_data
def test_an_evaluation_gets_throwaway_records_with_the_standard_alerts_and_leaves_the_apps_own_alone(
    monkeypatch,
):
    """Found on 2026-12-01: the author's audit log showed 120 hand-offs that no person had made. The team test and the AI judge had written to the app's own records."""
    from evaluation import throwaway

    own_records, own_usage = config.RADAR_STORE_PATH, memory.MEMORY_DB_PATH
    monkeypatch.setattr(config, "RADAR_STORE_PATH", own_records)  # put back after the test
    monkeypatch.setattr(memory, "MEMORY_DB_PATH", own_usage)
    store.log_event("a person", "a real event", "in the app's own records")
    folder = throwaway.use_throwaway_records(
        check_until=date(2025, 12, 15)
    )  # a short check keeps the test quick
    assert (
        folder / "radar.db" == config.RADAR_STORE_PATH
        and folder / "memory.db" == memory.MEMORY_DB_PATH
    )
    assert (
        folder != own_records.parent and store.audit_events() == []
    )  # an empty audit log of its own
    store.log_event("an evaluation", "delegated", "a hand-off made by a test run")
    assert (
        alert_check.checked_until() is None
    )  # the setting behind "Based on factory data up to" was not written
    monkeypatch.setattr(config, "RADAR_STORE_PATH", own_records)
    assert [e["action"] for e in store.audit_events()] == [
        "a real event"
    ]  # the app's own log has only what a person did


def test_the_team_test_and_the_ai_judge_switch_to_throwaway_records_before_they_ask_anything():
    for runner in ("run_team_eval.py", "run_deepeval.py"):
        source = (ROOT / "evaluation" / runner).read_text(encoding="utf-8")
        assert source.index("use_throwaway_records()") < source.index("if args.fake == args.ai"), (
            runner
        )


# ---------------------------------------------------------------- 5. no pop-up with the code's own field names (2026-12-01)
def test_a_layer_that_only_writes_a_number_or_draws_a_line_has_no_pop_up_with_raw_field_names():
    """Seen in the author's pages: hovering the "70% (n=30)" label of the "Who is worst?" chart showed "label_x 1.04, who ..., tag ...".
    The theme gives every layer a pop-up that lists its raw fields unless the layer says otherwise."""
    table = pd.DataFrame(
        {
            "entity": ["V04", "V07"],
            "otif": [0.0, 0.7],
            "cts": [0.0, 0.7],
            "vc": [1.0, 1.0],
            "lines": [10, 30],
            "small": [False, False],
        }
    )
    spec = charts.entity_chart(
        table, 0.95, {"V04": "Vendor 04 Cells", "V07": "Vendor 07 Boards"}
    ).to_dict()
    for layer in spec["layer"]:
        assert "tooltip" in layer["encoding"], (
            f"a layer of the chart has no rule for its pop-up: {layer['mark']}"
        )
    kinds = {
        (layer["mark"]["type"] if isinstance(layer["mark"], dict) else layer["mark"]): layer[
            "encoding"
        ]["tooltip"]
        for layer in spec["layer"]
    }
    assert kinds["text"] == {"value": None} and kinds["rule"] == {
        "value": None
    }  # the label and the target line: no pop-up
    assert (
        isinstance(kinds["bar"], list) and len(kinds["bar"]) >= 4
    )  # the bar keeps its pop-up, with a title for every line


def test_every_text_and_line_layer_in_the_charts_file_says_what_its_pop_up_is():
    source = (ROOT / "radar" / "charts.py").read_text(encoding="utf-8")
    assert source.count("NO_POPUP") >= 7  # its definition and six layers
    for found in __import__("re").finditer(r"mark_(text|rule)\(", source):
        after = source[found.start() : found.start() + 420]
        before = source[max(0, found.start() - 260) : found.start()]
        assert "tooltip" in after or "tooltip" in before, (
            f"near character {found.start()}: a {found.group(1)} layer without a rule for its pop-up"
        )


def test_the_list_of_loaded_files_says_that_it_holds_only_those_that_raised_alerts():
    page = (ROOT / "views" / "radar_upload.py").read_text(encoding="utf-8")
    assert "Loaded files that raised alerts (" in page and '"Files loaded earlier (' not in page
