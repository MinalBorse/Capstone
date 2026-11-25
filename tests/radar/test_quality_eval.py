# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""The evaluation of the quality view: which vendor-materials count as really affected, the marks, and that only a full run replaces the official report."""

import inspect

import pandas as pd

from evaluation import run_quality_eval as ev
from evaluation import run_record


def key():
    return pd.DataFrame(
        {
            "incident_type": ["SCRAP_SPIKE", "PRICE_JUMP", "SCRAP_SPIKE"],
            "start_date": ["2026-02-20", "2026-02-01", "2026-05-01"],
            "window_end": ["2026-04-06", "2026-04-01", "2026-05-20"],
            "entities": ["V06;R08;F03", "V07;R10", "V01;R01;F01"],
        }
    )


def test_a_scrap_spike_counts_from_14_days_after_it_starts_until_its_window_ends_and_nothing_else_counts():
    day = pd.Timestamp
    assert ev.really_affected(key(), day("2026-03-05")) == {}  # 13 days after the start
    assert ev.really_affected(key(), day("2026-03-06")) == {
        ("V06", "R08"): "F03"
    }  # exactly 14 days
    assert ev.really_affected(key(), day("2026-04-06")) == {
        ("V06", "R08"): "F03"
    }  # the last day of the window counts
    assert ev.really_affected(key(), day("2026-04-07")) == {}  # the price jump is not a scrap spike
    assert ev.really_affected(key(), day("2026-05-20")) == {("V01", "R01"): "F01"}


def test_the_marks_pass_on_a_good_result_and_name_each_one_that_fails():
    good = {"precision": 0.7, "recall": 0.9, "vendor_link_correct": 1.0}
    assert all(ok for _, ok, _ in ev.check_marks(good))
    bad = ev.check_marks({"precision": 0.5, "recall": 0.5, "vendor_link_correct": 0.0})
    assert [name for name, ok, _ in bad if not ok] == [
        "precision",
        "recall",
        "the vendor link is right",
    ]


def test_the_chosen_settings_are_the_ones_the_sweep_picked_on_the_tuning_factories_only():
    from radar import quality

    assert (quality.WINDOW_DAYS, quality.MIN_ORDERS, quality.MIN_SCRAP) == (30, 3, 0.05)
    assert (
        list(range(1001, 1011)) == ev.TUNING
        and list(range(2001, 2016)) == ev.CONFIRM
        and not set(ev.TUNING) & set(ev.CONFIRM)
    )


def test_only_the_full_run_replaces_the_official_report(tmp_path, monkeypatch):
    monkeypatch.setattr(run_record, "RESULTS", tmp_path)
    monkeypatch.setattr(run_record, "commit", lambda: "abc1234")
    monkeypatch.setattr(ev, "report", lambda results: "QUALITY REPORT 3 of 3 marks passed")
    (tmp_path / "quality_eval.md").write_text("OLD", encoding="utf-8")
    _, note = ev.finish({"sweep": {}}, full=False)
    assert (tmp_path / "quality_eval.md").read_text(
        encoding="utf-8"
    ) == "OLD" and "did NOT replace" in note
    _, note = ev.finish({"tuning": {}, "confirm": {}}, full=True)
    assert (tmp_path / "quality_eval.md").read_text(encoding="utf-8").startswith(
        "QUALITY REPORT"
    ) and "REPLACED" in note
    assert "finish(" in inspect.getsource(ev.main) and ".write_text(" not in inspect.getsource(
        ev.main
    )
