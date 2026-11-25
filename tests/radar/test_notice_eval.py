# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""The evaluation of the customer notice: the independent watch list agrees with the small factory worked out on paper, notices a wrong list, and only a full run replaces the official report."""

import inspect

from evaluation import run_notice_eval as ev
from evaluation import run_record
from radar import notice
from tests.radar.test_impact import AS_OF
from tests.radar.test_notice import tables

ROWS = [
    {
        "plant_id": "P1",
        "material_id": "R1",
        "status": "urgent",
        "warning_day": 5,
        "possible_day": 3,
    },
    {
        "plant_id": "P1",
        "material_id": "R2",
        "status": "ok",
        "warning_day": None,
        "possible_day": None,
    },
    {
        "plant_id": "P2",
        "material_id": "R1",
        "status": "below safety now",
        "warning_day": 1,
        "possible_day": 1,
    },
    {
        "plant_id": "P1",
        "material_id": "R5",
        "status": "possible",
        "warning_day": None,
        "possible_day": 9,
    },
]


def test_the_independent_watch_list_is_the_two_orders_worked_out_on_paper():
    assert ev.independent_watch(tables(), AS_OF, ROWS) == {
        "O1",
        "O3",
    }  # not O6 (due before the shortage), not O4 (only a possible shortage)


def test_the_module_and_the_independent_watch_list_agree_on_the_small_factory(monkeypatch):
    monkeypatch.setattr(notice.runout, "runout_rows", lambda t, a: ROWS)
    assert set(notice.watch_orders(tables(), AS_OF)["sales_order_id"]) == ev.independent_watch(
        tables(), AS_OF, ROWS
    )


def test_the_harness_notices_a_list_that_includes_a_possible_shortage_or_an_order_due_too_early(
    monkeypatch,
):
    monkeypatch.setattr(notice.runout, "runout_rows", lambda t, a: ROWS)
    truth = ev.independent_watch(tables(), AS_OF, ROWS)
    treating_possible_as_likely = [
        {**r, "status": "urgent", "warning_day": r["possible_day"]}
        if r["status"] == "possible"
        else r
        for r in ROWS
    ]
    assert (
        ev.independent_watch(tables(), AS_OF, treating_possible_as_likely) != truth
    )  # O4 would join
    assert {"O1", "O3", "O6"} != truth  # an order due before the shortage must not be on the list


def test_the_marks_pass_on_a_good_result_and_name_each_one_that_fails():
    good = {
        "cases": 10,
        "orders_exact": 10,
        "drafts": 5,
        "honest_drafts": 5,
        "personal_data_in_drafts": 0,
    }
    assert all(ok for _, ok, _ in ev.check_marks(good))
    bad = ev.check_marks(
        {**good, "orders_exact": 9, "honest_drafts": 4, "personal_data_in_drafts": 1}
    )
    assert [n for n, ok, _ in bad if not ok] == [
        "the watched orders equal the independent computation",
        "every draft is honest",
        "no personal data in a draft",
    ]


def test_only_a_run_of_the_full_set_of_factories_replaces_the_official_report(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(run_record, "RESULTS", tmp_path)
    monkeypatch.setattr(run_record, "commit", lambda: "abc1234")
    monkeypatch.setattr(ev, "report", lambda result: "NOTICE REPORT 3 of 3 marks passed")
    (tmp_path / "notice_eval.md").write_text("OLD", encoding="utf-8")
    _, note = ev.finish({}, "1001-1003", [1001, 1002, 1003])
    assert (tmp_path / "notice_eval.md").read_text(
        encoding="utf-8"
    ) == "OLD" and "did NOT replace" in note
    _, note = ev.finish({}, ev.DEFAULT_SEEDS, ev.lab.parse_seeds(ev.DEFAULT_SEEDS))
    assert (tmp_path / "notice_eval.md").read_text(encoding="utf-8").startswith(
        "NOTICE REPORT"
    ) and "REPLACED" in note
    assert "finish(" in inspect.getsource(ev.main) and ".write_text(" not in inspect.getsource(
        ev.main
    )
