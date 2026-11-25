# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
Inventory advice. The expected numbers were WORKED OUT ON PAPER (as of 2026-03-01; the 60 days are 2026-01-01 to 2026-03-01):

    daily use: 15 days of 40 and 45 days of 0       -> d = 600 / 60 = 10      variance = (15 x 30^2 + 45 x 10^2) / 60 = (13500 + 4500) / 60 = 300
    lead times of the received orders 8, 10, 12, 10, 10 -> L = median = 10     s_L^2 = (4 + 0 + 4 + 0 + 0) / 5 = 1.6
    needed = 1.65 x sqrt(10 x 300 + 10^2 x 1.6) = 1.65 x sqrt(3160) = 92.75  -> 92.8
    with only 2 received orders the planned lead time (14) is used and s_L is 0:  1.65 x sqrt(14 x 300) = 106.93 -> 106.9
    safety stock 60 is below 0.75 x 92.75 = 69.6: RAISE.   100 is fine.   200 is above 2 x 92.75 = 185.5: TRIM.
    stock on hand 800 with safety 60 and lot 100 is above 60 + 2 x 100 = 260: EXCESS
"""

import math

import pandas as pd

from radar import desk, inventory
from radar.context import RadarContext

AS_OF = pd.Timestamp("2026-03-01")
D = pd.Timestamp
LOGISTICS = RadarContext("lena", "Lena Roth", "analyst", "Logistics")
ADMIN = RadarContext("root", "Admin", "admin", "All")
SERIES = [40.0] * 15 + [0.0] * 45


def world(safety=60.0, stock=800.0, leads=(8, 10, 12, 10, 10), planned_lead=14):
    cons = [("k", "R1", 40.0, D("2026-01-01") + pd.Timedelta(days=n)) for n in range(15)]
    cons += [
        ("k", "R1", 999.0, D("2025-12-20")),
        ("k", "R1", 999.0, D("2026-03-02")),
    ]  # before the 60 days and after the as-of day: not counted
    po = []
    for i, lead in enumerate(leads):
        order = D("2025-10-01") + pd.Timedelta(days=10 * i)
        po.append(
            (
                f"PO{i}",
                10,
                "P1",
                "R1",
                order,
                order + pd.Timedelta(days=lead),
                order + pd.Timedelta(days=lead),
            )
        )
    po.append(
        ("POX", 10, "P1", "R1", D("2026-02-20"), D("2026-03-10"), D("2026-03-10"))
    )  # received after the as-of day: its lead time is not yet known
    po.append(("POY", 10, "P1", "R1", D("2026-02-25"), pd.NaT, pd.NaT))  # not received
    return {
        "consumption": pd.DataFrame(
            cons, columns=["order_id", "material_id", "qty", "posting_date"]
        ),
        "production_orders": pd.DataFrame([("k", "P1")], columns=["order_id", "plant_id"]),
        "purchase_orders": pd.DataFrame(
            po,
            columns=[
                "po_id",
                "po_item",
                "plant_id",
                "material_id",
                "order_date",
                "goods_receipt_date",
                "gr_posting_date",
            ],
        ),
        "material_plant": pd.DataFrame(
            [("P1", "R1", planned_lead, safety, 100.0)],
            columns=[
                "plant_id",
                "material_id",
                "planned_lead_time_days",
                "safety_stock_qty",
                "lot_size_qty",
            ],
        ),
        "stock_snapshot": pd.DataFrame(
            [(D("2026-03-01"), "P1", "R1", stock), (D("2026-03-02"), "P1", "R1", 1.0)],
            columns=["snapshot_date", "plant_id", "material_id", "stock_qty"],
        ),
    }


def test_the_formula_gives_the_numbers_worked_out_on_paper():
    need, d, lead, spread = inventory.needed_safety_stock(SERIES, [8, 10, 12, 10, 10], 14)
    assert (round(d, 6), lead, round(spread, 6)) == (
        10.0,
        10.0,
        round(math.sqrt(1.6), 6),
    ) and round(need, 1) == 92.8
    assert (
        round(inventory.needed_safety_stock(SERIES, [8, 10], 14)[0], 1) == 106.9
    )  # too few received orders: the planned lead time, and no lead time spread
    assert (
        inventory.needed_safety_stock([0.0] * 60, [8, 10, 12], 14)[0] == 0.0
    )  # a stock that is never used needs nothing


def test_only_the_last_five_and_eight_received_orders_count():
    many = [
        100,
        100,
        100,
        100,
        8,
        10,
        12,
        10,
        10,
    ]  # nine received orders: the last 5 give the median, the last 8 give the spread
    _, _, lead, spread = inventory.needed_safety_stock(SERIES, many, 14)
    assert lead == 10.0 and round(spread, 3) == round(__import__("statistics").pstdev(many[-8:]), 3)


def test_the_usual_use_counts_the_60_days_and_nothing_older_or_later():
    assert (
        inventory._usage(world(), AS_OF)[("P1", "R1")] == SERIES
    )  # 15 days of 40 (January 1 to 15), then 45 days of 0; the 999s are outside
    assert inventory._leads(world(), AS_OF, "P1", "R1") == [
        8,
        10,
        12,
        10,
        10,
    ]  # POX was received after the as-of day and POY not at all


def test_the_advice_is_raise_ok_or_trim_by_the_thresholds_and_excess_by_the_lots():
    raise_ = inventory.stock_advice(world(safety=60.0), AS_OF)[0]
    assert (
        raise_["advice"],
        raise_["safety_needed"],
        raise_["excess"],
        raise_["daily_use"],
        raise_["lead_days"],
        raise_["lead_spread"],
    ) == ("raise", 92.8, True, 10.0, 10.0, 1.26)
    assert (
        inventory.stock_advice(world(safety=100.0, stock=150.0), AS_OF)[0]["advice"] == "ok"
        and inventory.stock_advice(world(safety=100.0, stock=150.0), AS_OF)[0]["excess"] is False
    )
    trim = inventory.stock_advice(world(safety=200.0, stock=250.0), AS_OF)[0]
    assert trim["advice"] == "trim" and trim["excess"] is False  # 250 is not above 200 + 2 x 100
    assert (
        inventory.stock_advice(world(safety=69.0), AS_OF)[0]["advice"] == "raise"
        and inventory.stock_advice(world(safety=70.0), AS_OF)[0]["advice"] == "ok"
    )  # the line is 0.75 x 92.75 = 69.56


def test_nothing_after_the_as_of_day_changes_the_advice():
    """No peeking: the consumption of 03-02, the stock of 03-02 and the late receipt are all in the world and none of them counts."""
    assert (
        inventory.stock_advice(world(), AS_OF)[0]["stock_now"] == 800.0
        and inventory.stock_advice(world(), AS_OF)[0]["safety_needed"] == 92.8
    )


def test_the_text_names_the_stock_and_says_it_is_for_a_person_to_decide():
    text = inventory.advice_as_text(inventory.stock_advice(world(), AS_OF), AS_OF)
    assert text.startswith(
        "On 2026-03-01, of 1 stock: 1 to raise the safety stock of, 0 with a safety stock more than 2 times what the data needs, and 1 with more than 2 lots on hand above the safety stock."
    )
    assert (
        "- RAISE R1 at P1: safety stock 60, the data supports 92.8 (use 10 a day, lead time 10 days, spread 1.26)."
        in text
        and "- EXCESS R1 at P1: 800 on hand, safety stock 60, lot 100." in text
    )
    assert "master data decision for a person" in text


def test_the_table_lists_only_stocks_with_advice_and_has_plain_column_names():
    frame = inventory.advice_frame(inventory.stock_advice(world(), AS_OF))
    assert list(frame.columns) == [
        "Material",
        "Plant",
        "Advice",
        "Safety stock now",
        "Data supports",
        "Stock on hand",
        "Lot",
        "Use per day",
        "Lead time (days)",
    ]
    assert frame.loc[0, "Advice"] == "Raise the safety stock + excess on hand"
    assert (
        len(inventory.advice_frame(inventory.stock_advice(world(safety=100.0, stock=150.0), AS_OF)))
        == 0
    )  # nothing to say


def test_the_tool_is_for_logistics_and_admins_only(monkeypatch):
    monkeypatch.setattr(desk, "_tables", lambda: world())
    for who in (LOGISTICS, ADMIN):
        assert "1 to raise the safety stock of" in desk.get_inventory_advice_impl(who, "2026-03-01")
    for department in ("Purchasing", "Production"):
        assert desk.get_inventory_advice_impl(
            RadarContext("x", "X", "analyst", department), "2026-03-01"
        ).startswith("ERROR: this tool is for the Logistics department")
    assert desk.get_inventory_advice_impl(LOGISTICS, "not a date").startswith("ERROR")
    from radar.departments import allowed_tools

    assert (
        "get_inventory_advice" in allowed_tools("Logistics")
        and "get_inventory_advice" in allowed_tools("All")
        and "get_inventory_advice" not in allowed_tools("Production")
    )
