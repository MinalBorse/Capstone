# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
The evaluation of the impact chain must be able to FAIL. A harness that cannot fail proves nothing, so these tests break the module on purpose (ignore the deeper
levels of the bill of materials, ignore shipments, show a customer to Purchasing) and check that the harness notices each time.
"""

import inspect

import pandas as pd

from evaluation import run_impact_eval as ev
from evaluation import run_record
from radar import impact
from tests.radar.test_impact import AS_OF, world


def test_the_harness_and_the_module_agree_on_the_small_factory_for_every_vendor():
    for vendor in ("V1", "V2", "V3"):
        case = ev.compare(world(), AS_OF, vendor)
        assert case["exact"] and case["invariants"] and case["leaks"] == 0, vendor
    assert (
        ev.compare(world(), AS_OF, "V1")["orders"] == 3
    )  # the numbers worked out on paper in test_impact.py


def test_the_independent_computation_really_is_independent_of_the_module():
    source = inspect.getsource(ev.brute_force)
    assert "impact." not in source and "bom_closure" not in source and "open_orders" not in source


def test_the_harness_notices_a_module_that_ignores_the_deeper_levels_of_the_bill_of_materials(
    monkeypatch,
):
    monkeypatch.setattr(
        impact,
        "bom_closure",
        lambda tables, product, kids=None: {
            c: q for c, q in (kids or impact._children(tables)).get(product, [])
        },
    )  # only the first level
    assert (
        ev.compare(world(), AS_OF, "V1")["exact"] is False
    )  # R1 and R2 sit one level down, so F1 would be missed


def test_the_harness_notices_a_module_that_ignores_shipments(monkeypatch):
    def everything(tables, as_of):
        orders = tables["sales_orders"]
        return orders.assign(qty_open=orders["qty"])[
            ["sales_order_id", "customer_id", "material_id", "qty_open", "requested_date"]
        ].rename(columns={"material_id": "product"})

    monkeypatch.setattr(impact, "open_orders", everything)
    assert ev.compare(world(), AS_OF, "V1")["exact"] is False


def test_the_harness_notices_a_module_that_looks_at_the_future(monkeypatch):
    real = impact.open_orders
    monkeypatch.setattr(
        impact, "open_orders", lambda tables, as_of: real(tables, as_of + pd.Timedelta(days=30))
    )  # as if it knew about orders placed later and shipments made later
    assert (
        ev.compare(
            world(
                extra_orders=[
                    ("O5", "C2", "F1", 4, pd.Timestamp("2026-03-05"), pd.Timestamp("2026-03-20"))
                ]
            ),
            AS_OF,
            "V1",
        )["exact"]
        is False
    )


def test_the_privacy_check_catches_a_customer_a_sales_order_and_a_count_in_the_product_view(
    monkeypatch,
):
    monkeypatch.setattr(
        impact,
        "impact_as_text",
        lambda result, level="customer", limit=5: (
            "Vendor V1 feeds F1. C1 Alpha GmbH has order O1 for 10 units."
        ),
    )
    assert ev.compare(world(), AS_OF, "V1")["leaks"] >= 4  # C1, O1, the name, and the word units


def test_the_marks_pass_on_a_good_result_and_name_the_one_that_fails():
    good = {
        "cases": 10,
        "exact": 10,
        "invariants": 10,
        "leaks": 0,
        "seconds_p95": 0.5,
        "seconds_max": 0.7,
        "timed_calls": 4,
    }
    assert all(ok for _, ok, _ in ev.check_marks(good))
    bad = ev.check_marks({**good, "exact": 9, "leaks": 1, "seconds_p95": 3.0})
    assert [name for name, ok, _ in bad if not ok] == [
        "exact match with the independent computation",
        "no customer data in the Purchasing view",
        "fast",
    ]


def test_only_a_run_of_the_full_set_of_factories_replaces_the_official_report(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(run_record, "RESULTS", tmp_path)
    monkeypatch.setattr(run_record, "commit", lambda: "abc1234")
    monkeypatch.setattr(ev, "report", lambda result: "IMPACT REPORT 4 of 4 marks passed")
    (tmp_path / "impact_eval.md").write_text("OLD", encoding="utf-8")
    _, note = ev.finish({}, "1001-1003", [1001, 1002, 1003])
    assert (tmp_path / "impact_eval.md").read_text(
        encoding="utf-8"
    ) == "OLD" and "did NOT replace" in note
    _, note = ev.finish({}, ev.DEFAULT_SEEDS, ev.lab.parse_seeds(ev.DEFAULT_SEEDS))
    assert (tmp_path / "impact_eval.md").read_text(encoding="utf-8").startswith(
        "IMPACT REPORT"
    ) and "REPLACED" in note
    source = inspect.getsource(ev.main)
    assert "finish(" in source and ".write_text(" not in source
