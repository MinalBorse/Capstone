# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""The evaluation of the vendor risk ranking: which vendors count as affected, how the baselines choose, the marks, and that only a full run replaces the official report."""

import inspect

import pandas as pd

from evaluation import run_record
from evaluation import run_vendor_risk_eval as ev
from tests.radar.test_vendor_risk import AS_OF, world


def key():
    return pd.DataFrame(
        {
            "incident_type": [
                "SUPPLIER_LEADTIME_DRIFT",
                "SCRAP_SPIKE",
                "DEMAND_SURGE",
                "PRICE_JUMP",
            ],
            "start_date": ["2026-01-10", "2026-02-01", "2026-01-01", "2026-03-01"],
            "window_end": ["2026-03-01", "2026-02-20", "2026-04-01", "2026-05-01"],
            "entities": ["V10;R13", "V01;R01;F01", "F05;P3", "V03;R15"],
        }
    )


def test_an_incident_counts_from_21_days_after_it_starts_until_its_window_ends_and_only_vendor_incidents_count():
    day = pd.Timestamp
    assert (
        ev.active_vendors(key(), day("2026-01-30")) == {}
    )  # the drift began 01-10: 20 days, not yet 21
    assert ev.active_vendors(key(), day("2026-01-31")) == {
        "V10": "lead-time drift"
    }  # exactly 21 days
    assert ev.active_vendors(key(), day("2026-02-22")) == {
        "V10": "lead-time drift"
    }  # the scrap spike ended 02-20; the demand surge is not vendor-related
    assert ev.active_vendors(key(), day("2026-03-25")) == {
        "V03": "price jump"
    }  # the drift ended 03-01; the price jump began 03-01
    assert ev.active_vendors(key(), day("2026-03-01")) == {
        "V10": "lead-time drift"
    }  # the last day of the window counts; the price jump is not yet 21 days old


def test_the_three_worst_are_chosen_the_same_way_every_time_ties_by_vendor_id():
    values = pd.Series({"V3": 1.0, "V1": 1.0, "V2": 5.0, "V4": 0.0})
    assert ev.top3(values) == ["V2", "V1", "V3"]  # V1 and V3 tie: the lower id first
    assert ev.top3(values, worst_high=False) == ["V4", "V1", "V3"]


def test_the_two_baselines_on_the_small_factory():
    picks = ev.baselines(world(), AS_OF)
    assert picks["on-time share (baseline)"] == [
        "V1",
        "V2",
        "V3",
    ]  # V1 was on time in 3 of 5 receipts; V2 and V3 in all (no receipts counts as on time)
    assert picks["mean lateness (baseline)"] == [
        "V1",
        "V3",
        "V2",
    ]  # 3.33, then 0 (no receipts), then -0.5


def test_the_marks_pass_on_a_good_result_and_name_each_one_that_fails():
    good = {
        "recall_at_3": {"risk ranking": 0.65, "on-time share (baseline)": 0.40},
        "seconds_max": 0.2,
    }
    assert all(ok for _, ok, _ in ev.check_marks(good))
    bad = ev.check_marks(
        {
            "recall_at_3": {"risk ranking": 0.55, "on-time share (baseline)": 0.50},
            "seconds_max": 2.0,
        }
    )
    assert [name for name, ok, _ in bad if not ok] == [
        "recall at 3 of the risk ranking",
        "gain over the on-time share ordering",
        "speed for all vendors of one factory",
    ]


def test_only_the_full_run_replaces_the_official_report(tmp_path, monkeypatch):
    monkeypatch.setattr(run_record, "RESULTS", tmp_path)
    monkeypatch.setattr(run_record, "commit", lambda: "abc1234")
    monkeypatch.setattr(ev, "report", lambda results: "RISK REPORT 3 of 3 marks passed")
    (tmp_path / "vendor_risk_eval.md").write_text("OLD", encoding="utf-8")
    _, note = ev.finish({"tuning": {}}, full=False)
    assert (tmp_path / "vendor_risk_eval.md").read_text(
        encoding="utf-8"
    ) == "OLD" and "did NOT replace" in note
    _, note = ev.finish({"tuning": {}, "confirm": {}}, full=True)
    assert (tmp_path / "vendor_risk_eval.md").read_text(encoding="utf-8").startswith(
        "RISK REPORT"
    ) and "REPLACED" in note
    assert "finish(" in inspect.getsource(ev.main) and ".write_text(" not in inspect.getsource(
        ev.main
    )
