# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
Production readiness. The expected numbers were WORKED OUT ON PAPER (as of 2026-03-01, horizon 7 days, plant P1; F1 needs 2 x R1 and 1 x R2):

    stock on hand R1 420 (safety 400), R2 150 (safety 200: already below)    usual use (last 14 days): R1 140/14 = 10 a day, R2 70/14 = 5 a day
    open purchase order: 100 of R1 promised 2026-03-04
    order A  100 pieces, planned 03-03 (2 days)  needs R1 200, R2 100     order B  50 pieces, planned 03-05 (4 days)  needs R1 100, R2 50
    order E  10 pieces, planned 03-06 (5 days, its actual start 03-10 is not yet known on 03-01)  needs R1 20, R2 10
    order C is planned 03-12 (outside the 7 days) and order D has already started: both are left out
    available = stock + purchase orders promised by the start - usual use x days - what earlier orders reserve
      A: R1 420 + 0 - 20 - 0 = 400 (needs 200: fine)      R2 150 - 10 - 0 = 140 (needs 100: fine)
      B: R1 420 + 100 - 40 - 200 = 280 (needs 100: fine)  R2 150 - 20 - 100 = 30  (needs 50: SHORT by 20)
      E: R1 420 + 100 - 50 - 300 = 170 (needs 20: fine)   R2 150 - 25 - 150 = -25 (needs 10: SHORT by 10)
"""

import pandas as pd

from radar import desk, readiness
from radar.context import RadarContext

AS_OF = pd.Timestamp("2026-03-01")
D = pd.Timestamp
PRODUCER = RadarContext("paul", "Paul Wolf", "analyst", "Production")
ADMIN = RadarContext("root", "Admin", "admin", "All")


def world(extra_snapshots=()):
    return {
        "bom": pd.DataFrame(
            [("F1", "R1", 2.0, 1), ("F1", "R2", 1.0, 1)],
            columns=["parent_material_id", "child_material_id", "qty_per_parent", "level"],
        ),
        "production_orders": pd.DataFrame(
            [
                ("A", "F1", "P1", D("2026-03-03"), pd.NaT, 100),
                ("B", "F1", "P1", D("2026-03-05"), pd.NaT, 50),
                ("C", "F1", "P1", D("2026-03-12"), pd.NaT, 80),
                ("D", "F1", "P1", D("2026-03-04"), D("2026-02-28"), 80),
                ("E", "F1", "P1", D("2026-03-06"), D("2026-03-10"), 10),
            ],
            columns=[
                "order_id",
                "material_id",
                "plant_id",
                "planned_start",
                "actual_start",
                "qty_started",
            ],
        ),
        "stock_snapshot": pd.DataFrame(
            [
                (D("2026-03-01"), "P1", "R1", 420.0),
                (D("2026-03-01"), "P1", "R2", 150.0),
                (D("2026-02-28"), "P1", "R1", 999.0),
                *extra_snapshots,
            ],
            columns=["snapshot_date", "plant_id", "material_id", "stock_qty"],
        ),
        "material_plant": pd.DataFrame(
            [("P1", "R1", 400.0), ("P1", "R2", 200.0)],
            columns=["plant_id", "material_id", "safety_stock_qty"],
        ),
        "purchase_orders": pd.DataFrame(
            [("P1", "R1", D("2026-02-10"), D("2026-03-04"), pd.NaT, 100.0)],
            columns=[
                "plant_id",
                "material_id",
                "order_date",
                "promised_date",
                "gr_posting_date",
                "qty_ordered",
            ],
        ),
        "consumption": pd.DataFrame(
            [
                ("old", "R1", 140.0, D("2026-02-20")),
                ("old", "R2", 70.0, D("2026-02-20")),
                ("older", "R1", 500.0, D("2026-01-10")),
            ],
            columns=["order_id", "material_id", "qty", "posting_date"],
        ),
    }


def with_old_order(t):
    t["production_orders"] = pd.concat(
        [
            t["production_orders"],
            pd.DataFrame(
                [
                    ("old", "F1", "P1", D("2026-02-18"), D("2026-02-18"), 10),
                    ("older", "F1", "P1", D("2026-01-08"), D("2026-01-08"), 10),
                ],
                columns=t["production_orders"].columns,
            ),
        ],
        ignore_index=True,
    )
    return t


def test_the_requirement_is_the_quantity_per_unit_times_the_pieces():
    assert readiness.requirement(world(), "F1", 100) == {"R1": 200.0, "R2": 100.0}


def test_only_orders_not_started_and_planned_within_seven_days_are_looked_at():
    assert readiness.not_started(world(), AS_OF)["order_id"].tolist() == [
        "A",
        "B",
        "E",
    ]  # not C (too far), not D (already started); E's start on 03-10 is not yet known


def test_the_usual_use_is_the_consumption_of_the_last_14_days_per_day():
    assert readiness.daily_usage(with_old_order(world()), AS_OF) == {
        ("P1", "R1"): 10.0,
        ("P1", "R2"): 5.0,
    }  # the older consumption (January) is not counted


def test_b_and_e_are_short_of_r2_by_the_amounts_worked_out_on_paper_and_a_is_only_on_watch():
    rows = {r["order_id"]: r for r in readiness.look_ahead(with_old_order(world()), AS_OF)}
    assert list(rows) == ["A", "B", "E"]
    assert (rows["A"]["short"], rows["A"]["tier"], rows["A"]["below_safety"]) == (
        False,
        "watch",
        ["R2"],
    )
    assert (rows["B"]["short"], rows["B"]["short_of"], rows["B"]["tier"]) == (
        True,
        [("R2", 20.0)],
        "short",
    )
    assert (rows["E"]["short"], rows["E"]["short_of"]) == (True, [("R2", 10.0)])


def test_without_reserving_what_earlier_orders_take_nobody_is_short(monkeypatch):
    monkeypatch.setattr(
        readiness, "MODE", "usage"
    )  # B: R2 150 - 20 = 130 (needs 50); E: 150 - 25 = 125 (needs 10)
    assert [r["tier"] for r in readiness.look_ahead(with_old_order(world()), AS_OF)] == [
        "watch",
        "watch",
        "watch",
    ]


def test_a_purchase_order_promised_after_the_start_does_not_help_that_order_but_helps_the_one_after_it():
    """R1 stock 215 instead of 420. The 100 of R1 are promised 03-04: after order A starts (03-03) but before order B starts (03-05)."""
    t = with_old_order(world())
    t["stock_snapshot"].loc[
        (t["stock_snapshot"]["material_id"] == "R1")
        & (t["stock_snapshot"]["snapshot_date"] == AS_OF),
        "stock_qty",
    ] = 215.0
    rows = {r["order_id"]: r for r in readiness.look_ahead(t, AS_OF)}
    assert (
        ("R1", 5.0) in rows["A"]["short_of"]
    )  # 215 - 20 = 195 against the 200 needed: the delivery of 03-04 is too late for A and is not counted
    assert (
        ("R1", 25.0) in rows["B"]["short_of"]
    )  # 215 + 100 - 40 - 200 = 75 against 100: the delivery IS counted for B (without it B would be short by 100)


def test_nothing_after_the_as_of_day_changes_the_look_ahead():
    """No peeking: a stock snapshot of a later day (an empty store) changes nothing."""
    base = readiness.look_ahead(with_old_order(world()), AS_OF)
    later = with_old_order(
        world(
            extra_snapshots=[(D("2026-03-02"), "P1", "R1", 0.0), (D("2026-03-02"), "P1", "R2", 0.0)]
        )
    )
    assert readiness.look_ahead(later, AS_OF) == base


def test_the_text_names_the_short_orders_first_then_the_watch_orders_and_is_not_a_promise():
    text = readiness.readiness_as_text(readiness.look_ahead(with_old_order(world()), AS_OF), AS_OF)
    assert text.startswith(
        "On 2026-03-01, 3 production orders start in the next 7 days; 2 are short of material and 1 more has a material already below its safety stock (watch)."
    )
    assert (
        "- SHORT: order B (F1 at P1, 50 pieces, planned 2026-03-05): R2 short by 20." in text
        and "- SHORT: order E (F1 at P1, 10 pieces, planned 2026-03-06): R2 short by 10." in text
    )
    assert (
        "- WATCH: order A (F1 at P1, planned 2026-03-03): R2 already below the safety stock."
        in text
        and text.index("SHORT: order B") < text.index("WATCH: order A")
    )
    assert "A warning, not a promise" in text
    assert readiness.readiness_as_text([], AS_OF).startswith(
        "On 2026-03-01 no production order is planned to start in the next 7 days"
    )


def test_the_table_has_plain_column_names_and_statuses():
    frame = readiness.readiness_frame(readiness.look_ahead(with_old_order(world()), AS_OF))
    assert list(frame.columns) == [
        "Order",
        "Product",
        "Plant",
        "Planned start",
        "Pieces",
        "Status",
        "Short of",
        "Below safety",
    ]
    assert (
        frame["Status"].tolist()
        == ["Watch: a material below safety", "Short of material", "Short of material"]
        and frame.loc[1, "Short of"] == "R2 by 20"
    )


def test_the_tool_is_for_production_and_admins_only(monkeypatch):
    monkeypatch.setattr(desk, "_tables", lambda: with_old_order(world()))
    for who in (PRODUCER, ADMIN):
        assert "2 are short of material" in desk.get_readiness_impl(who, "2026-03-01")
    for department in ("Purchasing", "Logistics"):
        assert desk.get_readiness_impl(
            RadarContext("x", "X", "analyst", department), "2026-03-01"
        ).startswith("ERROR: this tool is for the Production department")
    assert desk.get_readiness_impl(PRODUCER, "not a date").startswith("ERROR")
    from radar.departments import allowed_tools

    assert (
        "get_readiness" in allowed_tools("Production")
        and "get_readiness" in allowed_tools("All")
        and "get_readiness" not in allowed_tools("Logistics")
    )
