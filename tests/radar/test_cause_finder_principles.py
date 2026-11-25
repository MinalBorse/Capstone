# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
The cause finder tells a VENDOR SLOWDOWN from a MASTER DATA ERROR by their HISTORY (changed 2026-11-25). Tiny made-up factories with known answers:

  * master data error: the plan was far below reality from the very START of the data;
  * vendor slowdown:   the plan matched reality at first, then the vendor became slower, and may still be slow months later.

The old rule judged the plan against the LATEST receipts, so a slowdown looked like a master data error (the first 30 random factories: 77 of 113
vendor slowdowns were blamed on master data). These tests pin the new behaviour with hand-made tables, in addition to the planted incidents of the
shipped factory (test_cost_bridge_and_graph.py) and the 25 random factories behind docs/README_full.md section 12m.
"""

import pandas as pd

from radar import investigation_graph as ig

START = pd.Timestamp("2025-10-06")
ALERT_DAY = pd.Timestamp("2026-06-01")


def world(
    received: list[tuple[str, float]],
    open_orders: list[tuple[str, str]] = (),
    planned: float = 14.0,
) -> dict:
    """A one-vendor, one-material factory. `received`: (order date, lead time in days). `open_orders`: (order date, promised date), not yet received."""
    rows = []
    for order_date, lead in received:
        ordered = pd.Timestamp(order_date)
        arrived = ordered + pd.Timedelta(days=lead)
        rows.append(
            {
                "vendor_id": "V01",
                "plant_id": "P1",
                "material_id": "R01",
                "order_date": ordered,
                "promised_date": ordered + pd.Timedelta(days=14),
                "goods_receipt_date": arrived,
                "gr_posting_date": arrived,
                "lead_time_days": lead,
                "unit_price": 10.0,
            }
        )
    for order_date, promised in open_orders:
        rows.append(
            {
                "vendor_id": "V01",
                "plant_id": "P1",
                "material_id": "R01",
                "order_date": pd.Timestamp(order_date),
                "promised_date": pd.Timestamp(promised),
                "goods_receipt_date": pd.NaT,
                "gr_posting_date": pd.NaT,
                "lead_time_days": float("nan"),
                "unit_price": 10.0,
            }
        )
    return {
        "purchase_orders": pd.DataFrame(rows),
        "info_records": pd.DataFrame({"material_id": ["R01"], "vendor_id": ["V01"]}),
        "material_plant": pd.DataFrame(
            {"material_id": ["R01"], "plant_id": ["P1"], "planned_lead_time_days": [planned]}
        ),
        "consumption": pd.DataFrame(
            {
                "material_id": ["R01"] * 130,
                "posting_date": [ALERT_DAY - pd.Timedelta(days=d) for d in range(130)],
                "qty": [10.0] * 130,
            }
        ),
        "inspection_lots": pd.DataFrame(
            columns=["batch_id", "inspection_date", "defects_found", "sample_size", "vendor_id"]
        ),
    }


def weekly(first: str, count: int, lead: float) -> list[tuple[str, float]]:
    return [
        ((pd.Timestamp(first) + pd.Timedelta(days=7 * i)).strftime("%Y-%m-%d"), lead)
        for i in range(count)
    ]


def investigate(t: dict) -> dict:
    alert = {
        "alert_type": "STOCK_COVER_BREACH",
        "first_detected": ALERT_DAY.strftime("%Y-%m-%d"),
        "evidence": {"material_id": "R01", "plant_id": "P1", "vendor_id": "V01"},
    }
    return ig.investigate(ig.build_investigation_graph(t), alert)


def confidence(run: dict, cause: str) -> float:
    return next((f["confidence"] for f in run["findings"] if f["cause"] == cause), 0.0)


def test_a_vendor_that_slowed_down_long_ago_is_still_a_slowdown_not_a_master_data_error():
    """Lead time 14 days (as planned) for months, then 28 days for the last 4 months: the plan now looks far too short, but it was right at first."""
    history = weekly("2025-10-06", 18, 14.0) + weekly(
        "2026-02-09", 16, 28.0
    )  # slow since mid-February, nothing new in the last 28 days
    run = investigate(world(history, planned=14.0))
    assert run["ranking"][0]["cause"] == "vendor_slowdown"
    assert (
        confidence(run, "master_data_error") == 0.0
    )  # the earliest receipts match the plan: no master data gap from the start
    assert confidence(run, "vendor_slowdown") >= 0.5


def test_a_gap_between_plan_and_reality_that_existed_from_the_start_is_a_master_data_error():
    """Planned 7 days, but the real lead time has been 21 days since the first order: that is a master data error, and the vendor did not change."""
    run = investigate(world(weekly("2025-10-06", 36, 21.0), planned=7.0))
    assert run["ranking"][0]["cause"] == "master_data_error"
    assert confidence(run, "vendor_slowdown") == 0.0  # no change over time


def test_open_orders_far_past_their_promise_are_evidence_of_a_slow_vendor():
    """A slow vendor delivers FEWER orders: only one order arrived in the last 28 days, but three are open and overdue."""
    history = weekly("2025-10-06", 18, 14.0) + [("2026-04-20", 30.0)]  # one late arrival in May ...
    history = [h for h in history if h[0] <= "2026-02-01"] + [
        ("2026-04-20", 41.0)
    ]  # ... and long ago the vendor was fast
    waiting = [
        ("2026-04-05", "2026-04-19"),
        ("2026-04-12", "2026-04-26"),
        ("2026-04-19", "2026-05-03"),
    ]
    with_open = investigate(world(history, open_orders=waiting, planned=14.0))
    without_open = investigate(world(history, planned=14.0))
    assert confidence(with_open, "vendor_slowdown") > confidence(without_open, "vendor_slowdown")
    assert with_open["ranking"][0]["cause"] == "vendor_slowdown"


def test_an_open_order_that_is_not_yet_overdue_is_not_evidence_of_anything():
    fresh = [("2026-05-28", "2026-06-11")]  # ordered 4 days ago, promised in 10 days
    healthy = weekly("2025-10-06", 36, 14.0)
    assert confidence(investigate(world(healthy, open_orders=fresh)), "vendor_slowdown") == 0.0


def test_with_too_little_history_the_latest_receipts_are_still_used_for_master_data():
    """Only four receipts exist and all are recent: there is no 'start of the data' to judge by, so the old comparison stays."""
    run = investigate(
        world(weekly("2026-04-20", 4, 21.0), planned=7.0)
    )  # four receipts, the last on the alert day
    assert confidence(run, "master_data_error") >= 0.9


def test_a_normal_healthy_vendor_produces_no_slowdown_finding():
    run = investigate(world(weekly("2025-10-06", 36, 14.0), planned=14.0))
    assert confidence(run, "vendor_slowdown") == 0.0 and confidence(run, "master_data_error") == 0.0
