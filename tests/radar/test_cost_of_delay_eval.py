# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""The evaluation of the cost of delay: the independent computation agrees on the small factory worked out on paper, notices a wrong value, and only a full run replaces the official report."""

import inspect

from evaluation import run_cost_of_delay_eval as ev
from evaluation import run_record
from radar import cost_of_delay as cod
from tests.radar.test_cost_of_delay import AS_OF, tables


def test_the_independent_computation_gives_the_numbers_worked_out_on_paper():
    t = tables()
    costs = ev.independent_unit_costs(t, AS_OF)
    assert costs == {"F1": 16.5, "F3": 30.0}
    assert ev.independent_estimate(t, AS_OF, "V1", costs) == {
        "rows": [("F1", 16, 16.5, 264.0), ("F3", 3, 30.0, 90.0)],
        "value": 354.0,
        "penalty": 24.78,
        "carrying": 0.68,
        "cost": 25.46,
    }


def test_the_module_and_the_independent_computation_agree_on_every_vendor_of_the_small_factory():
    t = tables()
    costs = ev.independent_unit_costs(t, AS_OF)
    for vendor in ("V1", "V2", "V3"):
        ours = cod.estimate(t, AS_OF, vendor, ev.DELAY, ev.PENALTY, ev.CARRYING)
        assert ev.matches(ours, ev.independent_estimate(t, AS_OF, vendor, costs)), vendor


def test_the_harness_notices_a_wrong_unit_cost_a_peek_at_the_future_and_a_wrong_formula(
    monkeypatch,
):
    t = tables()
    costs = ev.independent_unit_costs(t, AS_OF)
    theirs = ev.independent_estimate(t, AS_OF, "V1", costs)
    real = cod.standard_unit_costs
    monkeypatch.setattr(
        cod, "standard_unit_costs", lambda tb, day: {p: c * 2 for p, c in real(tb, day).items()}
    )
    assert not ev.matches(
        cod.estimate(t, AS_OF, "V1", ev.DELAY, ev.PENALTY, ev.CARRYING), theirs
    )  # costs twice too high
    monkeypatch.setattr(
        cod,
        "standard_unit_costs",
        lambda tb, day: real(tb, day + __import__("pandas").Timedelta(days=30)),
    )  # as if it saw p3, which finishes later
    assert not ev.matches(cod.estimate(t, AS_OF, "V1", ev.DELAY, ev.PENALTY, ev.CARRYING), theirs)
    monkeypatch.undo()
    wrong = cod.estimate(t, AS_OF, "V1", ev.DELAY, ev.PENALTY, ev.CARRYING)
    wrong["totals"]["carrying"] = 0.07  # carrying cost off by a factor of ten
    assert not ev.matches(wrong, theirs)


def test_the_marks_pass_on_a_good_result_and_name_each_one_that_fails():
    good = {"cases": 10, "exact": 10, "seconds_p95": 0.5, "seconds_max": 0.7}
    assert all(ok for _, ok, _ in ev.check_marks(good))
    assert [
        n for n, ok, _ in ev.check_marks({**good, "exact": 9, "seconds_p95": 3.0}) if not ok
    ] == ["value and cost equal the independent computation", "fast"]


def test_only_a_run_of_the_full_set_of_factories_replaces_the_official_report(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(run_record, "RESULTS", tmp_path)
    monkeypatch.setattr(run_record, "commit", lambda: "abc1234")
    monkeypatch.setattr(ev, "report", lambda result: "COST REPORT 2 of 2 marks passed")
    (tmp_path / "cost_of_delay_eval.md").write_text("OLD", encoding="utf-8")
    _, note = ev.finish({}, "1001-1003", [1001, 1002, 1003])
    assert (tmp_path / "cost_of_delay_eval.md").read_text(
        encoding="utf-8"
    ) == "OLD" and "did NOT replace" in note
    _, note = ev.finish({}, ev.DEFAULT_SEEDS, ev.lab.parse_seeds(ev.DEFAULT_SEEDS))
    assert (tmp_path / "cost_of_delay_eval.md").read_text(encoding="utf-8").startswith(
        "COST REPORT"
    ) and "REPLACED" in note
    assert "finish(" in inspect.getsource(ev.main) and ".write_text(" not in inspect.getsource(
        ev.main
    )
