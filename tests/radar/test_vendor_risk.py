# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
The vendor risk ranking. The expected numbers were WORKED OUT ON PAPER for a small factory (as of 2026-06-30):

    V1  receipts in the last 90 days were 4, 6 and 0 days late      -> lateness (4+6+0)/3 = 3.333
        their lead times 20, 26, 15 against 10 and 10 before        -> shift (20+26+15)/3 - 10 = 10.333
        price 10, 10 earlier and 12 on the latest order             -> price jump 12/10 - 1 = 0.2
    V2  receipts 1 day early and on time; 5 defects in 100 pieces   -> lateness -0.5, defect rate 0.05
    V3  one open order past its promised date                       -> overdue 1
    percentiles (3 vendors: 1/3, 2/3, 1; a tie shares the middle, 0.5) and the average of the five give  V1 0.8, V3 0.633, V2 0.567
"""

import pandas as pd

from radar import desk, vendor_risk
from radar.context import RadarContext

AS_OF = pd.Timestamp("2026-06-30")
D = pd.Timestamp
NAT = pd.NaT


def world(extra_po=(), extra_lots=()):
    cols = [
        "vendor_id",
        "material_id",
        "order_date",
        "promised_date",
        "goods_receipt_date",
        "lead_time_days",
        "unit_price",
    ]
    po = [
        ("V1", "R1", D("2026-04-20"), D("2026-05-10"), D("2026-05-14"), 20, 10.0),
        ("V1", "R1", D("2026-05-01"), D("2026-06-01"), D("2026-06-07"), 26, 10.0),
        ("V1", "R1", D("2026-06-05"), D("2026-06-20"), D("2026-06-20"), 15, 12.0),
        ("V1", "R1", D("2026-01-15"), D("2026-02-20"), D("2026-02-20"), 10, 10.0),
        ("V1", "R1", D("2026-02-15"), D("2026-03-01"), D("2026-03-01"), 10, 10.0),
        ("V2", "R2", D("2026-05-01"), D("2026-06-01"), D("2026-05-31"), 10, 5.0),
        ("V2", "R2", D("2026-05-20"), D("2026-06-15"), D("2026-06-15"), 10, 5.0),
        ("V2", "R2", D("2026-02-01"), D("2026-03-01"), D("2026-03-01"), 10, 5.0),
        ("V3", "R3", D("2026-05-25"), D("2026-06-10"), NAT, None, 7.0),
        *extra_po,
    ]
    lots = [
        ("V1", D("2026-03-10"), 50, 0),
        ("V2", D("2026-04-10"), 50, 5),
        ("V2", D("2026-05-10"), 50, 0),
        *extra_lots,
    ]
    return {
        "vendors": pd.DataFrame({"vendor_id": ["V1", "V2", "V3"]}),
        "purchase_orders": pd.DataFrame(po, columns=cols),
        "inspection_lots": pd.DataFrame(
            lots, columns=["vendor_id", "inspection_date", "sample_size", "defects_found"]
        ),
    }


def test_the_five_signals_are_the_numbers_worked_out_on_paper():
    raw = vendor_risk.signals(world(), AS_OF)
    assert raw.loc["V1"].round(3).to_dict() == {
        "lateness": 3.333,
        "lead_time_shift": 10.333,
        "defect_rate": 0.0,
        "price_jump": 0.2,
        "overdue_orders": 0.0,
    }
    assert raw.loc["V2"].round(3).to_dict() == {
        "lateness": -0.5,
        "lead_time_shift": 0.0,
        "defect_rate": 0.05,
        "price_jump": 0.0,
        "overdue_orders": 0.0,
    }
    assert raw.loc["V3"].to_dict() == {
        "lateness": 0.0,
        "lead_time_shift": 0.0,
        "defect_rate": 0.0,
        "price_jump": 0.0,
        "overdue_orders": 1.0,
    }  # no data gives no signal


def test_the_ranking_is_v1_then_v3_then_v2_with_the_scores_worked_out_on_paper():
    rows = vendor_risk.rank_vendors(world(), AS_OF)
    assert [(r["vendor_id"], r["score"]) for r in rows] == [
        ("V1", 0.8),
        ("V3", 0.633),
        ("V2", 0.567),
    ]
    assert {r["vendor_id"]: r["stands_out"] for r in rows} == {
        "V1": ["lateness", "lead_time_shift"],
        "V3": ["overdue_orders"],
        "V2": ["defect_rate"],
    }


def test_a_vendor_with_no_signal_at_all_is_not_pushed_up_and_equal_vendors_are_ordered_by_id():
    t = world()
    t["purchase_orders"] = t["purchase_orders"].iloc[0:0]
    t["inspection_lots"] = t["inspection_lots"].iloc[0:0]
    rows = vendor_risk.rank_vendors(t, AS_OF)
    assert (
        [r["vendor_id"] for r in rows] == ["V1", "V2", "V3"]
        and len({r["score"] for r in rows}) == 1
        and all(r["stands_out"] == [] for r in rows)
    )


def test_nothing_after_the_as_of_day_can_change_the_ranking():
    """No peeking: a very late receipt, a bad lot and a price jump that all happen after the as-of day change nothing."""
    base = vendor_risk.rank_vendors(world(), AS_OF)
    future = world(
        extra_po=[("V2", "R2", D("2026-07-05"), D("2026-07-20"), D("2026-08-30"), 56, 99.0)],
        extra_lots=[("V2", D("2026-07-10"), 50, 40)],
    )
    # an order PLACED on the as-of day or earlier but received later is open on the as-of day: it must not count as received
    future["purchase_orders"].loc[len(future["purchase_orders"])] = [
        "V1",
        "R1",
        D("2026-06-20"),
        D("2026-06-25"),
        D("2026-07-15"),
        25,
        10.0,
    ]
    changed = vendor_risk.rank_vendors(future, AS_OF)
    assert [r["vendor_id"] for r in changed] == [
        r["vendor_id"] for r in base
    ]  # the order is the same
    assert (
        vendor_risk.signals(future, AS_OF).loc["V2"].to_dict()
        == vendor_risk.signals(world(), AS_OF).loc["V2"].to_dict()
    )  # V2 sees nothing of its future
    assert (
        vendor_risk.signals(future, AS_OF).loc["V1", "overdue_orders"] == 1.0
    )  # V1's order of 06-20 is open on 06-30 and past its date 06-25: it counts as overdue, not as received


def test_the_text_names_the_signals_that_stand_out_and_says_it_is_not_about_blame():
    rows = vendor_risk.rank_vendors(world(), AS_OF)
    text = vendor_risk.ranking_as_text(rows, AS_OF, 3)
    assert text.startswith("Vendors to look at first on 2026-06-30")
    assert (
        "1. V1 (score 0.80): +3.3 days against the promise; lead time +10.3 days against the 90 days before."
        in text
    )
    assert (
        "2. V3 (score 0.63): 1 open order past the promised date." in text
        and "3. V2 (score 0.57): 5.0% defects at inspection." in text
    )
    assert "does not say whose fault anything is" in text and "wrong planned lead time" in text
    assert (
        vendor_risk.ranking_as_text(rows, AS_OF, 1).count("\n") == 2
    )  # a heading, one vendor, the basis


def test_the_table_has_plain_column_names():
    frame = vendor_risk.ranking_frame(vendor_risk.rank_vendors(world(), AS_OF))
    assert list(frame.columns) == [
        "Rank",
        "Vendor",
        "Score",
        "Late vs promise (days)",
        "Lead time change (days)",
        "Defect rate",
        "Price increase",
        "Open orders past date",
    ]
    assert (
        frame["Vendor"].tolist() == ["V1", "V3", "V2"]
        and frame.loc[0, "Price increase"] == "20%"
        and frame.loc[2, "Defect rate"] == "5.0%"
    )


def test_the_tool_is_for_purchasing_and_admins_only(monkeypatch):
    monkeypatch.setattr(desk, "_tables", lambda: world())
    purchaser = RadarContext("maria", "Maria Keller", "steward", "Purchasing")
    admin = RadarContext("root", "Admin", "admin", "All")
    for who in (purchaser, admin):
        assert desk.get_vendor_ranking_impl(who, "2026-06-30", 3).startswith(
            "Vendors to look at first on 2026-06-30"
        )
    for department in ("Logistics", "Production"):
        assert desk.get_vendor_ranking_impl(
            RadarContext("x", "X", "analyst", department), "2026-06-30"
        ).startswith("ERROR")
    assert desk.get_vendor_ranking_impl(purchaser, "not a date").startswith("ERROR")


def test_the_tool_is_offered_to_purchasing_only():
    from radar.departments import allowed_tools

    assert "get_vendor_ranking" in allowed_tools(
        "Purchasing"
    ) and "get_vendor_ranking" in allowed_tools("All")
    assert "get_vendor_ranking" not in allowed_tools(
        "Logistics"
    ) and "get_vendor_ranking" not in allowed_tools("Production")
