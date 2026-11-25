# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""The evaluation of the readiness look-ahead: the requirement check against consumption, the marks, and that only a full run replaces the official report."""

import inspect

import pandas as pd

from evaluation import run_readiness_eval as ev
from evaluation import run_record
from tests.radar.test_readiness import D, world


def test_the_requirement_check_counts_the_rows_within_five_percent_of_what_was_consumed():
    t = world()
    t["production_orders"] = pd.DataFrame(
        [("X", "F1", "P1", D("2026-02-01"), D("2026-02-01"), 100, D("2026-02-03"))],
        columns=[
            "order_id",
            "material_id",
            "plant_id",
            "planned_start",
            "actual_start",
            "qty_started",
            "actual_finish",
        ],
    )
    t["consumption"] = pd.DataFrame(
        [("X", "R1", 198.0, D("2026-02-02")), ("X", "R2", 120.0, D("2026-02-02"))],
        columns=["order_id", "material_id", "qty", "posting_date"],
    )
    assert ev.requirement_check(t) == (
        1,
        2,
    )  # R1: 198 against 200 is within 5%; R2: 120 against 100 is not


def test_the_marks_pass_on_a_good_result_and_name_each_one_that_fails():
    good = {
        "requirement_within_5pct": 0.95,
        "requirement_rows": 100,
        "precision": 0.7,
        "recall": 0.4,
        "baseline_precision": 0.5,
        "seconds_max": 0.3,
    }
    assert all(ok for _, ok, _ in ev.check_marks(good))
    bad = ev.check_marks(
        {
            **good,
            "requirement_within_5pct": 0.8,
            "precision": 0.5,
            "recall": 0.2,
            "seconds_max": 2.0,
        }
    )
    assert [name for name, ok, _ in bad if not ok] == [
        "requirement within 5% of what was consumed",
        "precision of the short flag",
        "recall of the short flag",
        "precision gain over 'a component is below safety'",
        "speed for one look-ahead of one factory",
    ]


def test_only_the_full_run_replaces_the_official_report(tmp_path, monkeypatch):
    monkeypatch.setattr(run_record, "RESULTS", tmp_path)
    monkeypatch.setattr(run_record, "commit", lambda: "abc1234")
    monkeypatch.setattr(ev, "report", lambda results: "READINESS REPORT 3 of 5 marks passed")
    (tmp_path / "readiness_eval.md").write_text("OLD", encoding="utf-8")
    _, note = ev.finish({"tuning": {}}, full=False)
    assert (tmp_path / "readiness_eval.md").read_text(
        encoding="utf-8"
    ) == "OLD" and "did NOT replace" in note
    _, note = ev.finish({"tuning": {}, "confirm": {}}, full=True)
    assert (tmp_path / "readiness_eval.md").read_text(encoding="utf-8").startswith(
        "READINESS REPORT"
    ) and "REPLACED" in note
    assert "finish(" in inspect.getsource(ev.main) and ".write_text(" not in inspect.getsource(
        ev.main
    )
