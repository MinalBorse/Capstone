# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
The daily briefing. Each item is one call to its source module, so the items are checked on the small factories whose answers were worked out on paper in the tests of those modules:
    bad batches (test_quality.py, as of 2026-06-30)      B1 8.0% and B4 6.0%  -> 2 batches, the worst is B1 from V1
    orders short of material (test_readiness.py)        B and E short, A on watch, 3 orders -> 2 short, 1 on watch
    stocks to raise (test_inventory.py)                  1 raise, 0 trim, 1 excess, of 1 stock
    customers to inform (test_notice.py)                 1 customer (Alpha GmbH) with 2 orders
    vendors to look at first (test_vendor_risk.py)       V1 0.80, V3 0.63, V2 0.57
"""

import pandas as pd

from radar import briefing, config, db, desk, detectors, runout
from radar.context import RadarContext
from tests.radar import test_inventory, test_notice, test_quality, test_readiness, test_vendor_risk

D = pd.Timestamp
AS_OF = D("2026-03-01")


def stub(key):
    return lambda tables, as_of: {
        "key": key,
        "label": key.title(),
        "value": 1,
        "detail": "all fine",
    }


def test_each_department_gets_its_own_sections_and_admins_get_every_section_once(monkeypatch):
    monkeypatch.setattr(briefing, "BUILDERS", {k: stub(k) for k in briefing.BUILDERS})
    keys = lambda department: [i["key"] for i in briefing.build({}, AS_OF, department)]  # noqa: E731
    assert keys("Purchasing") == ["overdue", "vendors", "batches"]
    assert keys("Production") == ["readiness", "batches"]
    assert keys("Logistics") == ["runout", "notices", "inventory"]
    assert keys("All") == [
        "overdue",
        "vendors",
        "batches",
        "readiness",
        "runout",
        "notices",
        "inventory",
    ]  # 'batches' is in two departments and appears once


def test_the_batches_item_is_the_two_suspects_of_the_small_factory_with_the_worst_first():
    item = briefing._batches(test_quality.world(), test_quality.AS_OF)
    assert (item["value"], item["detail"]) == (2, "2 batches: worst: batch B1 (V1), scrap 8.0%")
    assert (
        briefing._batches(test_quality.world(), D("2026-03-01"))["detail"] == "no batch looks bad"
    )


def test_the_readiness_item_counts_short_orders_and_watch_orders():
    item = briefing._readiness(
        test_readiness.with_old_order(test_readiness.world()), test_readiness.AS_OF
    )
    assert (item["value"], item["watch"], item["detail"]) == (
        2,
        1,
        "2 short and 1 on watch, of 3 orders starting in the next 7 days",
    )


def test_the_inventory_item_counts_raise_trim_and_excess():
    item = briefing._inventory(test_inventory.world(), test_inventory.AS_OF)
    assert (item["value"], item["trim"], item["excess"], item["detail"]) == (
        1,
        0,
        1,
        "1 to raise, 0 too high, 1 with excess on hand, of 1 stock",
    )


def test_the_notices_item_counts_customers_and_their_orders(monkeypatch):
    from tests.radar.test_impact import fake_runout

    fake_runout(monkeypatch)
    item = briefing._notices(test_notice.tables(), test_notice.AS_OF)
    assert (item["value"], item["orders"], item["detail"]) == (
        1,
        2,
        "1 customer with 2 orders due on or after a likely shortage",
    )


def test_the_runout_item_counts_likely_and_possible_stocks(monkeypatch):
    rows = [{"status": s} for s in ("urgent", "possible", "ok", "below safety now", "watch")]
    monkeypatch.setattr(runout, "runout_rows", lambda tables, as_of: rows)
    item = briefing._runout({}, AS_OF)
    assert (item["value"], item["possible"], item["detail"]) == (
        3,
        1,
        "3 likely and 1 possible, of 5 stocks, within 30 days",
    )


def test_the_vendors_item_names_the_three_worst_with_their_scores():
    item = briefing._vendors(test_vendor_risk.world(), test_vendor_risk.AS_OF)
    assert (item["top"], item["detail"]) == (
        ["V1", "V3", "V2"],
        "V1 (score 0.80), V3 (score 0.63), V2 (score 0.57)",
    )


def test_the_text_has_a_line_per_item_and_says_it_decides_nothing():
    items = [
        {
            "key": "a",
            "label": "Open orders past their date",
            "value": 3,
            "detail": "3 orders from 2 vendors",
        },
        {"key": "b", "label": "Batches that look bad", "value": 0, "detail": "no batch looks bad"},
    ]
    text = briefing.briefing_as_text(items, AS_OF, "Purchasing")
    assert text.splitlines()[0] == "Daily briefing for Purchasing on 2026-03-01:"
    assert (
        "- Open orders past their date: 3. 3 orders from 2 vendors." in text
        and "- Batches that look bad: 0. No batch looks bad." in text
        and "decides nothing" in text
    )
    assert briefing.briefing_as_text(items, AS_OF, "All").startswith(
        "Daily briefing for all departments on 2026-03-01:"
    )
    assert list(briefing.briefing_frame(items).columns) == ["What", "Now", "Detail"]


def test_the_tool_gives_every_department_its_own_briefing_and_admins_all(monkeypatch):
    monkeypatch.setattr(briefing, "BUILDERS", {k: stub(k) for k in briefing.BUILDERS})
    monkeypatch.setattr(desk, "_tables", lambda: {})

    def text(department):
        return desk.get_daily_briefing_impl(
            RadarContext("x", "X", "analyst", department), "2026-03-01"
        )

    assert (
        "- Overdue:" in text("Purchasing")
        and "- Readiness:" not in text("Purchasing")
        and "- Notices:" not in text("Purchasing")
    )
    assert "- Readiness:" in text("Production") and "- Overdue:" not in text("Production")
    assert "- Notices:" in text("Logistics") and "- Vendors:" not in text("Logistics")
    assert all(f"- {k.title()}:" in text("All") for k in briefing.BUILDERS) and text(
        "Purchasing"
    ).startswith("Daily briefing for Purchasing on 2026-03-01")
    assert desk.get_daily_briefing_impl(
        RadarContext("x", "X", "analyst", "Logistics"), "not a date"
    ).startswith("ERROR")
    from radar.departments import allowed_tools

    assert all(
        "get_daily_briefing" in allowed_tools(d)
        for d in ("Purchasing", "Production", "Logistics", "All")
    )


def test_on_the_real_practice_factory_the_numbers_equal_their_sources_and_no_department_sees_what_it_must_not():
    tables = detectors.prepare(db.load_tables(config.EBIKE_DB_PATH))
    from evaluation import run_briefing_eval as ev

    as_of = pd.Timestamp(config.SIM_TODAY)
    for department in ("Purchasing", "Production", "Logistics"):
        items = briefing.build(tables, as_of, department)
        assert {i["key"]: i["value"] for i in items} == ev.direct_values(tables, as_of, department)
        assert (
            ev.leaks(briefing.briefing_as_text(items, as_of, department), department, tables) == []
        )
