# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""The scoring logic, the cooldown, and the saved backtest results."""

import json
from datetime import date

import pytest
from pydantic import ValidationError

from radar import simulator
from radar.alerts import Alert, apply_cooldown
from radar.config import PROJECT_ROOT


def _alert(alert_type, entity, day, department="Purchasing"):
    return Alert(
        alert_id=f"{alert_type}:{entity}:{day}",
        alert_type=alert_type,
        entity=entity,
        department=department,
        severity="warn",
        first_detected=day,
        message="m",
        evidence={},
    )


KEY = simulator.load_answer_key(PROJECT_ROOT / "datasets" / "ebike" / "answer_key_dev.csv")


def test_a_direct_hit_counts_and_gives_days_to_detect():
    result = simulator.score([_alert("PRICE_JUMP", "V07|R10", "2026-06-04")], KEY)
    i4 = [i for i in result["incidents"] if i["incident_id"] == "I4"][0]
    assert i4["detected"] and i4["days_to_detect"] == 8


def test_a_missed_incident_is_reported_as_missed():
    result = simulator.score([], KEY)
    assert result["incidents_detected"] == 0 and result["recall"] == 0


def test_an_unrelated_alert_is_a_false_alarm():
    result = simulator.score([_alert("PRICE_JUMP", "V01|R01", "2026-06-04")], KEY)
    assert result["false_alarms"] == 1


def test_an_alert_in_the_clean_window_is_counted_separately():
    result = simulator.score([_alert("PRICE_JUMP", "V01|R01", "2025-11-01")], KEY)
    assert result["false_alarms_in_clean_window"] == 1


def test_a_downstream_effect_is_not_a_false_alarm():
    alert = _alert(
        "STOCK_COVER_BREACH", "P1|R04", "2026-03-27", "Logistics"
    )  # caused by incident 5
    assert simulator.score([alert], KEY)["false_alarms"] == 0


def test_a_repeat_of_a_known_problem_is_a_reminder_not_a_false_alarm():
    first = _alert("PRICE_JUMP", "V07|R10", "2026-06-04")
    later = _alert("PRICE_JUMP", "V07|R10", "2026-09-01")  # outside the window, same problem
    result = simulator.score([first, later], KEY)
    assert result["alerts_reminders"] == 1 and result["false_alarms"] == 0


def test_cooldown_blocks_a_repeat_for_30_days_then_allows_it():
    history = {}
    item = {
        "alert_type": "PRICE_JUMP",
        "entity": "V07|R10",
        "department": "Purchasing",
        "severity": "warn",
        "as_of": "2026-06-04",
        "message": "m",
        "evidence": {},
    }
    assert len(apply_cooldown([item], history, date(2026, 6, 4))) == 1
    assert len(apply_cooldown([item], history, date(2026, 6, 20))) == 0  # too soon
    assert len(apply_cooldown([item], history, date(2026, 7, 5))) == 1  # 31 days later


def test_an_alert_with_a_wrong_value_is_rejected():
    with pytest.raises(ValidationError):  # Pydantic refuses severity="banana"
        Alert(
            alert_id="x",
            alert_type="PRICE_JUMP",
            entity="e",
            department="Purchasing",
            severity="banana",
            first_detected="2026-01-01",
            message="m",
            evidence={},
        )


def test_saved_backtest_meets_the_dev_targets():
    """Run evaluation/run_radar_backtest.py first; this checks its saved numbers against the targets."""
    path = PROJECT_ROOT / "evaluation" / "results" / "radar_dev.json"
    if not path.exists():
        pytest.skip("run evaluation/run_radar_backtest.py first")
    from evaluation.radar_targets import DEV_TARGETS

    result = json.loads(path.read_text())
    assert result["incidents_detected"] >= DEV_TARGETS["min_incidents_detected"]
    assert result["precision"] >= DEV_TARGETS["min_precision"]
    assert result["false_alarms_in_clean_window"] <= DEV_TARGETS["max_false_alarms_in_clean_window"]
    assert result["cause_accuracy"] >= DEV_TARGETS["min_cause_accuracy"]
