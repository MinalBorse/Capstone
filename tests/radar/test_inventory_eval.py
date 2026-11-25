# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""The evaluation of the inventory advice: the independent formula, the marks, and that only a full run replaces the official report."""

import inspect

import pandas as pd

from evaluation import run_inventory_eval as ev
from evaluation import run_record
from radar import inventory
from tests.radar.test_inventory import AS_OF, world


def test_the_independent_computation_equals_the_module_on_the_small_factory_in_every_case():
    for safety in (60.0, 100.0, 200.0):
        row = inventory.stock_advice(world(safety=safety), AS_OF)[0]
        assert (
            round(ev.independent_needed(world(safety=safety), AS_OF, "P1", "R1", 14), 1)
            == row["safety_needed"]
            == 92.8
        )
    few = world(leads=(8, 10))
    assert (
        round(ev.independent_needed(few, AS_OF, "P1", "R1", 14), 1)
        == inventory.stock_advice(few, AS_OF)[0]["safety_needed"]
        == 106.9
    )


def test_the_independent_computation_really_is_independent_of_the_module():
    source = inspect.getsource(ev.independent_needed)
    assert (
        "inventory._usage" not in source
        and "inventory._leads" not in source
        and "needed_safety_stock" not in source
        and "groupby" not in source
    )


def test_the_marks_pass_on_a_good_result_and_name_each_one_that_fails():
    good = {
        "raise_lift": 1.7,
        "too_much_ratio": 0.65,
        "raise_share": 0.07,
        "safety_exact": 100,
        "safety_compared": 100,
    }
    assert all(ok for _, ok, _ in ev.check_marks(good))
    bad = ev.check_marks(
        {
            "raise_lift": 1.1,
            "too_much_ratio": 0.9,
            "raise_share": 0.6,
            "safety_exact": 99,
            "safety_compared": 100,
        }
    )
    assert [name for name, ok, _ in bad if not ok] == [
        "late-start rate of the RAISE stocks against the unflagged",
        "late-start rate of the TOO MUCH stocks against the unflagged",
        "the raise advice flags a sensible share",
        "the safety stock equals the independent computation",
    ]
    assert (
        ev.check_marks({**good, "raise_share": 0.01})[2][1] is False
    )  # flagging almost nothing says nothing either


def test_only_the_full_run_replaces_the_official_report(tmp_path, monkeypatch):
    monkeypatch.setattr(run_record, "RESULTS", tmp_path)
    monkeypatch.setattr(run_record, "commit", lambda: "abc1234")
    monkeypatch.setattr(ev, "report", lambda results: "INVENTORY REPORT 4 of 4 marks passed")
    (tmp_path / "inventory_eval.md").write_text("OLD", encoding="utf-8")
    _, note = ev.finish({"tuning": {}}, full=False)
    assert (tmp_path / "inventory_eval.md").read_text(
        encoding="utf-8"
    ) == "OLD" and "did NOT replace" in note
    _, note = ev.finish({"tuning": {}, "confirm": {}}, full=True)
    assert (tmp_path / "inventory_eval.md").read_text(encoding="utf-8").startswith(
        "INVENTORY REPORT"
    ) and "REPLACED" in note
    assert "finish(" in inspect.getsource(ev.main) and ".write_text(" not in inspect.getsource(
        ev.main
    )
    assert isinstance(pd.Timestamp("2026-03-01"), pd.Timestamp)
