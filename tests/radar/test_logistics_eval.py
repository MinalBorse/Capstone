# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""The evaluation of the logistics rules: the factory plans, the marks, and that only a full run replaces the official report."""

import inspect

from datasets.ebike import generate
from evaluation import run_logistics_eval as ev
from evaluation import run_record


def test_every_logistics_plan_keeps_the_practice_incidents_and_adds_three_valid_logistics_incidents():
    for seed in (3001, 3005, 4001, 4012):
        plan = ev.logistics_plan(seed)
        assert {"I1", "I2", "I3", "I4", "I5", "I7", "I8", "I9"} <= set(plan)
        assert (
            plan["I8"]["carrier"] in generate.CARRIERS
            and plan["I9"]["carrier"] in generate.CARRIERS
            and plan["I8"]["carrier"] != plan["I9"]["carrier"]
        )
        assert (
            1 <= int(plan["I7"]["customer"][1:]) <= 20
            and plan["I7"]["release_day"] == plan["I7"]["to_day"] + 15
        )
        assert (
            plan["I8"]["to_day"] - plan["I8"]["from_day"] == 45
            and plan["I9"]["factor"] == 1.3
            and plan["I8"]["extra_days"] == 3
        )
        assert (
            max(plan["I7"]["release_day"], plan["I8"]["to_day"], plan["I9"]["to_day"]) < 457
        )  # inside the 457 days of data
        assert ev.logistics_plan(seed) == plan  # the same seed always gives the same plan


def test_the_logistics_plan_does_not_touch_the_practice_incidents_of_the_random_factory():
    from evaluation.random_factories import random_plan

    base = random_plan(3001)
    plan = ev.logistics_plan(3001)
    assert all(plan[k] == base[k] for k in base)


def test_the_marks_pass_on_a_good_result_and_name_each_one_that_fails():
    good = {
        "recall": 0.95,
        "recall_by_kind": {"A": [1.0, 5], "B": [0.9, 5], "C": [0.95, 5]},
        "false_alarms_per_factory": 0.2,
        "median_days_to_detect": 9.0,
        "seconds_max": 0.2,
    }
    assert all(ok for _, ok, _ in ev.check_marks(good))
    bad = ev.check_marks(
        {
            "recall": 0.7,
            "recall_by_kind": {"A": [1.0, 5], "B": [0.4, 5], "C": [0.7, 5]},
            "false_alarms_per_factory": 3.0,
            "median_days_to_detect": 20,
            "seconds_max": 0.9,
        }
    )
    assert [name for name, ok, _ in bad if not ok] == [
        "recall over all planted logistics incidents",
        "recall of each of the three kinds",
        "false alarms per factory",
        "median days from the start to the first alert",
        "speed: the three rules for one day",
    ]
    assert (
        ev.check_marks({**good, "median_days_to_detect": None})[3][1] is False
    )  # nothing found means no median: that cannot pass


def test_the_three_incident_types_map_to_the_three_alert_types():
    assert ev.KINDS == {
        "CUSTOMER_HOLD": "BACKLOG_AGE",
        "CARRIER_DELAY": "CARRIER_DELAY",
        "FREIGHT_JUMP": "FREIGHT_COST_JUMP",
    }


def test_only_the_full_run_replaces_the_official_report(tmp_path, monkeypatch):
    monkeypatch.setattr(run_record, "RESULTS", tmp_path)
    monkeypatch.setattr(run_record, "commit", lambda: "abc1234")
    monkeypatch.setattr(ev, "report", lambda results: "LOGISTICS REPORT 5 of 5 marks passed")
    (tmp_path / "logistics_eval.md").write_text("OLD", encoding="utf-8")
    _, note = ev.finish({"tuning": {}}, full=False)
    assert (tmp_path / "logistics_eval.md").read_text(
        encoding="utf-8"
    ) == "OLD" and "did NOT replace" in note
    _, note = ev.finish({"tuning": {}, "confirm": {}}, full=True)
    assert (tmp_path / "logistics_eval.md").read_text(encoding="utf-8").startswith(
        "LOGISTICS REPORT"
    ) and "REPLACED" in note
    assert "finish(" in inspect.getsource(ev.main) and ".write_text(" not in inspect.getsource(
        ev.main
    )
