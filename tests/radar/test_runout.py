# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
The run-out projection: the vendor's usual lateness, the usual ordering rhythm, the two tiers, the page text and the tool.
The expected numbers were WORKED OUT ON PAPER (see each test), not copied from the code. The most important test is "no peeking": nothing
that happens after the as-of day may change a projection.
"""

import time

import pandas as pd
import pytest

from evaluation import run_runout_eval as ev
from radar import desk, runout, whatif
from radar.context import RadarContext
from radar.departments import allowed_tools

AS_OF = pd.Timestamp("2026-03-01")
PLANNER = RadarContext("lena", "Lena Roth", "analyst", "Logistics")
STEWARD = RadarContext("maria", "Maria Keller", "steward", "Purchasing")
PRODUCER = RadarContext("paul", "Paul Wolf", "analyst", "Production")
ADMIN = RadarContext("root", "Admin", "admin", "All")
PO_COLUMNS = [
    "po_id",
    "vendor_id",
    "plant_id",
    "material_id",
    "order_date",
    "promised_date",
    "goods_receipt_date",
    "gr_posting_date",
    "qty_ordered",
    "qty_received",
]


def world(
    material="R1",
    stock=100.0,
    use14=140.0,
    safety=30.0,
    history=(),
    open_orders=(),
    vendor="V1",
    plant="P1",
):
    """One stock. history: (order day offset, quantity, lead days, days late) of orders already RECEIVED. open_orders: (promised day offset, quantity)."""
    rows = []
    for i, (offset, qty, lead, late) in enumerate(history):
        ordered = AS_OF + pd.Timedelta(days=offset)
        got = ordered + pd.Timedelta(days=lead)
        rows.append(
            (
                f"{material}-h{i}",
                vendor,
                plant,
                material,
                ordered,
                got - pd.Timedelta(days=late),
                got,
                got,
                qty,
                qty,
            )
        )
    for i, (promised, qty) in enumerate(open_orders):
        rows.append(
            (
                f"{material}-o{i}",
                vendor,
                plant,
                material,
                AS_OF - pd.Timedelta(days=5),
                AS_OF + pd.Timedelta(days=promised),
                pd.NaT,
                pd.NaT,
                qty,
                0.0,
            )
        )
    return {
        "stock_snapshot": pd.DataFrame(
            {
                "snapshot_date": [AS_OF],
                "plant_id": [plant],
                "material_id": [material],
                "stock_qty": [stock],
            }
        ),
        "production_orders": pd.DataFrame({"order_id": ["O1"], "plant_id": [plant]}),
        "consumption": pd.DataFrame(
            {
                "order_id": ["O1"],
                "material_id": [material],
                "qty": [use14],
                "posting_date": [AS_OF - pd.Timedelta(days=1)],
            }
        ),
        "material_plant": pd.DataFrame(
            {"material_id": [material], "plant_id": [plant], "safety_stock_qty": [safety]}
        ),
        "purchase_orders": pd.DataFrame(rows, columns=PO_COLUMNS),
    }


def together(*worlds):
    """Several stocks in one set of tables."""
    # the shared production order must appear once: real order ids are unique, and a repeated one would multiply the use when the tables are joined
    return {
        key: pd.concat([w[key] for w in worlds], ignore_index=True)
        .drop_duplicates()
        .reset_index(drop=True)
        for key in worlds[0]
    }


FIVE_WEEKLY = [
    (-48, 100.0, 5, 0),
    (-38, 100.0, 5, 0),
    (-28, 100.0, 5, 0),
    (-18, 100.0, 5, 0),
    (-8, 100.0, 5, 0),
]  # an order every 10 days, 100 each, 5 days lead, never late


# ---------------------------------------------------------------- the vendor's usual lateness
def test_the_usual_lateness_is_the_median_of_the_recent_receipts_and_never_negative():
    late_two = [(-60 + 10 * i, 50.0, 10, 2) for i in range(5)]
    assert (
        whatif.typical_lateness_days(world(history=late_two), AS_OF, "V1", "R1") == 2
    )  # five orders, each 2 days after the promise
    early = [(-60 + 10 * i, 50.0, 10, -3) for i in range(5)]
    assert (
        whatif.typical_lateness_days(world(history=early), AS_OF, "V1", "R1") == 0
    )  # delivering early is not credited


def test_with_too_little_history_for_the_material_the_vendors_other_materials_are_used_and_with_none_it_is_zero():
    few = world(
        material="R1", history=[(-60, 50.0, 10, 4), (-50, 50.0, 10, 4)]
    )  # 2 orders, 4 days late
    many = world(
        material="R2", history=[(-60 + 10 * i, 50.0, 10, 1) for i in range(5)]
    )  # 5 orders, 1 day late
    assert (
        whatif.typical_lateness_days(together(few, many), AS_OF, "V1", "R1") == 1
    )  # median of seven values: five 1s and two 4s
    assert (
        whatif.typical_lateness_days(world(material="R1"), AS_OF, "V1", "R1") == 0
    )  # no history at all


def test_one_extremely_late_history_is_capped_so_it_cannot_move_everything_by_months():
    assert (
        whatif.typical_lateness_days(
            world(history=[(-80 + 10 * i, 50.0, 60, 50) for i in range(5)]), AS_OF, "V1", "R1"
        )
        == 30
    )


# ---------------------------------------------------------------- the usual ordering rhythm
def test_the_usual_rhythm_is_gap_quantity_lead_and_the_last_order():
    gap, qty, lead, last = whatif.usual_rhythm(world(history=FIVE_WEEKLY), AS_OF, "P1", "R1")
    assert (gap, qty, lead) == (10, 100.0, 5) and last == AS_OF - pd.Timedelta(days=8)


def test_the_rhythm_needs_four_orders_and_three_received_ones():
    assert (
        whatif.usual_rhythm(world(history=FIVE_WEEKLY[:3]), AS_OF, "P1", "R1") is None
    )  # only 3 orders
    two_received = world(
        history=FIVE_WEEKLY[:2], open_orders=[(5, 100.0), (6, 100.0)]
    )  # 4 orders but only 2 received
    assert whatif.usual_rhythm(two_received, AS_OF, "P1", "R1") is None


# ---------------------------------------------------------------- the projection with the two options
def test_the_plain_projection_is_unchanged_and_the_lateness_option_moves_the_arrival():
    # stock 100, use 10 a day, 50 promised in 5 days. Plain: the order arrives on day 5, the lowest point is 60 (day 4).
    # This vendor is usually 3 days late, so with risk_adjust it arrives on day 8: days 1 to 7 give 90, 80, 70, 60, 50, 40, 30 -> lowest 30.
    t = world(open_orders=[(5, 50.0)], history=[(-60 + 10 * i, 50.0, 10, 3) for i in range(5)])
    assert whatif.projection(t, AS_OF, "P1", "R1")["lowest_stock"] == 60.0
    p = whatif.projection(t, AS_OF, "P1", "R1", risk_adjust=True)
    assert p["lowest_stock"] == 30.0 and p["arrival_basis"] == "promised date plus usual lateness"


def test_the_rhythm_option_adds_the_next_orders():
    # stock 100, use 10 a day, safety 30, no open order. Plain: day 7 = 30 (not below), day 8 = 20 -> below safety on day 8.
    # Orders come every 10 days of 100 with 5 days lead; the last was 8 days ago, so the next is placed on day 2 and arrives on day 7 (stock 40 -> 130),
    # the one after is placed on day 12 and arrives on day 17 (stock 40 -> 130 again): it never goes below 30.
    t = world(history=FIVE_WEEKLY)
    assert whatif.projection(t, AS_OF, "P1", "R1")["_safety_day"] == 8
    p = whatif.projection(t, AS_OF, "P1", "R1", risk_adjust=True, replenish=True)
    assert p["_safety_day"] is None and p["_arrivals"][7] == 100.0 and p["_arrivals"][17] == 100.0
    assert "usual ordering rhythm" in p["arrival_basis"]


def test_nothing_after_the_as_of_day_can_change_a_projection():
    """No peeking: add receipts, use, snapshots and a new order that all lie AFTER the as-of day; the projection must not change."""
    base = world(history=FIVE_WEEKLY, open_orders=[(5, 50.0)])
    future = {k: v.copy() for k, v in base.items()}
    later = AS_OF + pd.Timedelta(days=3)
    future["stock_snapshot"] = pd.concat(
        [
            future["stock_snapshot"],
            pd.DataFrame(
                {
                    "snapshot_date": [later],
                    "plant_id": ["P1"],
                    "material_id": ["R1"],
                    "stock_qty": [9999.0],
                }
            ),
        ]
    )
    future["consumption"] = pd.concat(
        [
            future["consumption"],
            pd.DataFrame(
                {
                    "order_id": ["O1"],
                    "material_id": ["R1"],
                    "qty": [5000.0],
                    "posting_date": [later],
                }
            ),
        ]
    )
    future["purchase_orders"] = pd.concat(
        [
            future["purchase_orders"],
            pd.DataFrame(
                [
                    (
                        "F1",
                        "V1",
                        "P1",
                        "R1",
                        later,
                        later + pd.Timedelta(days=4),
                        later + pd.Timedelta(days=40),
                        later + pd.Timedelta(days=40),
                        999.0,
                        999.0,
                    )
                ],
                columns=PO_COLUMNS,
            ),
        ]
    )
    future["purchase_orders"].loc[
        future["purchase_orders"]["po_id"] == "R1-o0", ["goods_receipt_date", "gr_posting_date"]
    ] = AS_OF + pd.Timedelta(
        days=20
    )  # the open order really arrived late: unknowable on the as-of day
    a = whatif.projection(base, AS_OF, "P1", "R1", risk_adjust=True, replenish=True)
    b = whatif.projection(future, AS_OF, "P1", "R1", risk_adjust=True, replenish=True)
    for key in (
        "_stock",
        "_usage",
        "_safety",
        "_arrivals",
        "_safety_day",
        "first_below_safety",
        "lowest_stock",
    ):
        assert a[key] == b[key], key


# ---------------------------------------------------------------- the warning day and the two tiers
def test_the_warning_day_with_a_margin_and_a_higher_use():
    p = {"_stock": 100.0, "_safety": 30.0, "_usage": 10.0, "_arrivals": {}}
    assert (
        runout.warning_day(p, 1.0, 1.0) == 8
    )  # 100 - 10 d < 30 first on day 8 (day 7 is exactly 30)
    assert runout.warning_day(p, 1.5, 1.0) == 6  # below 45 first on day 6 (40; day 5 is 50)
    assert (
        runout.warning_day(p, 1.0, 2.0) == 4
    )  # 20 a day: 100 - 20 d < 30 first on day 4 (20; day 3 is 40)
    assert runout.warning_day({**p, "_stock": 5000.0}, 1.0, 1.0, horizon=60) is None
    assert (
        runout.warning_day(whatif.projection(world(), AS_OF, "P1", "R1"), 1.0, 1.0)
        == whatif.projection(world(), AS_OF, "P1", "R1")["_safety_day"]
    )  # margin 1 and factor 1 repeat the projection


def five_stocks():
    return together(
        world(material="R1", stock=20.0),  # already below its safety stock of 30
        world(material="R2", stock=80.0),  # 80 - 10 d < 30 on day 6: within a week
        world(material="R3", stock=5000.0),  # plenty
        world(
            material="R4",
            stock=200.0,
            safety=100.0,
            open_orders=[(10 * k, 100.0) for k in range(1, 7)],
        ),  # dips to 140 on day 6 (below 150) but never below 100
        world(material="R5", stock=130.0),  # 130 - 10 d < 30 on day 11: within a month
    )


def test_the_run_out_table_orders_by_urgency_with_the_right_tier_for_each_stock():
    rows = runout.runout_rows(five_stocks(), AS_OF, mode="promised")
    assert [(r["material_id"], r["status"]) for r in rows] == [
        ("R1", "below safety now"),
        ("R2", "urgent"),
        ("R5", "watch"),
        ("R4", "possible"),
        ("R3", "ok"),
    ]
    by = {r["material_id"]: r for r in rows}
    assert (
        by["R2"]["warning_day"] == 6
        and by["R5"]["warning_day"] == 11
        and by["R4"]["possible_day"] == 6
        and by["R4"]["warning_day"] is None
    )
    assert by["R2"]["warning_date"] == "2026-03-07"


def test_the_summary_sentence_and_the_text_say_what_is_likely_and_what_is_only_possible():
    rows = runout.runout_rows(five_stocks(), AS_OF, mode="promised")
    sentence = runout.summary_sentence(rows)
    assert sentence.startswith(
        "3 of 5 stocks are likely to fall below their safety level within 30 days. The first is R1 at P1, which is below its safety level now."
    )
    assert "1 more could if things go a bit worse." in sentence
    text = runout.runout_as_text(rows, limit=2)
    assert (
        text.count("\n- ") == 2 and "R3" not in text and "projection, not a promise" in text
    )  # only the 2 most urgent, never the stocks that are fine
    assert (
        runout.summary_sentence(runout.runout_rows(world(stock=5000.0), AS_OF))
        == "None of the 1 stocks is expected to fall below its safety level within 30 days."
    )
    assert runout.summary_sentence([]) == "There is no stock data to project."


# ---------------------------------------------------------------- the tool
def test_only_logistics_and_admins_get_the_tool(monkeypatch):
    monkeypatch.setattr(desk, "_tables", lambda: five_stocks())
    assert "get_runout_dates" in allowed_tools("Logistics") and "get_runout_dates" in allowed_tools(
        "All"
    )
    assert "get_runout_dates" not in allowed_tools(
        "Purchasing"
    ) and "get_runout_dates" not in allowed_tools("Production")
    for who in (STEWARD, PRODUCER):
        assert desk.get_runout_dates_impl(who, "2026-03-01").startswith(
            "ERROR: this tool is for the Logistics department"
        )
    text = desk.get_runout_dates_impl(PLANNER, "2026-03-01", 3)
    assert "R1 at P1" in text and "projection, not a promise" in text and text.count("\n- ") == 3
    assert desk.get_runout_dates_impl(ADMIN, "2026-03-01").startswith("3 of 5 stocks")
    assert desk.get_runout_dates_impl(PLANNER, "not a date").startswith("ERROR")


# ---------------------------------------------------------------- the evaluation helpers
def test_the_scoring_of_warnings_against_what_really_happened():
    rows = [
        {"predicted": 3, "actual": 5},  # warned, and it happened: right, 2 days off
        {"predicted": 3, "actual": None},  # warned, nothing happened: a false alarm
        {"predicted": None, "actual": 4},  # no warning, but it happened: missed
        {"predicted": None, "actual": None},  # quiet and fine
        {
            "predicted": 40,
            "actual": 10,
        },  # a warning for day 40 is outside the 30 judged days: counts as no warning, so it was missed
    ]
    s = ev.score(rows)
    assert (s["tp"], s["fp"], s["fn"], s["tn"]) == (1, 1, 2, 1)
    assert (
        s["precision"] == 0.5
        and round(s["recall"], 3) == 0.333
        and round(s["f1"], 2) == 0.4
        and s["mean_days_error"] == 2.0
    )


def test_the_truth_is_the_first_real_day_below_safety_within_30_days_and_only_from_the_days_after():
    snapshots = pd.DataFrame(
        {
            "snapshot_date": [AS_OF + pd.Timedelta(days=d) for d in range(0, 6)],
            "plant_id": "P1",
            "material_id": "R1",
            "stock_qty": [10.0, 50.0, 40.0, 25.0, 20.0, 60.0],
        }
    )
    t = {**world(safety=30.0), "stock_snapshot": snapshots}
    assert (
        ev.truth_day(t, "P1", "R1", AS_OF) == 3
    )  # day 0 is the as-of day itself (ignored); days 1, 2 are 50, 40; day 3 is 25: below 30
    assert (
        ev.truth_day(
            {**t, "stock_snapshot": snapshots[snapshots["stock_qty"] >= 30]}, "P1", "R1", AS_OF
        )
        is None
    )
    assert ev.pairs(five_stocks()) == [
        ("P1", "R1"),
        ("P1", "R2"),
        ("P1", "R3"),
        ("P1", "R4"),
        ("P1", "R5"),
    ]


def test_a_table_for_every_stock_of_the_practice_factory_is_ready_quickly(tables):
    started = time.time()
    rows = runout.runout_rows(tables, pd.Timestamp("2026-03-01"))
    assert (
        time.time() - started < 10
    )  # the registered mark is 5 seconds on a quiet machine; the test allows a busy one
    assert len(rows) == len(ev.pairs(tables)) and {r["status"] for r in rows} <= {
        "below safety now",
        "urgent",
        "watch",
        "possible",
        "ok",
    }
    order = ["below safety now", "urgent", "watch", "possible", "ok"]
    assert [order.index(r["status"]) for r in rows] == sorted(
        order.index(r["status"]) for r in rows
    )  # most urgent first
    assert pytest is not None


# ---------------------------------------------------------------- how the table is shown
def test_the_displayed_table_has_plain_columns_dashes_and_day_numbers_and_never_the_word_none():
    frame = runout.display_frame(runout.runout_rows(five_stocks(), AS_OF, mode="promised"))
    assert list(frame.columns) == [
        "Material",
        "Plant",
        "Status",
        "Stock now",
        "Safety stock",
        "Use per day",
        "Days of cover",
        "Open orders",
        "Likely below safety on",
        "Possible by",
    ]
    by = frame.set_index("Material")
    assert (
        by.loc["R1", "Status"] == "Below safety now"
        and by.loc["R2", "Status"] == "Urgent (within 7 days)"
        and by.loc["R5", "Status"] == "Watch (within 30 days)"
    )
    assert by.loc["R4", "Status"] == "Possible (within 30 days)" and by.loc["R3", "Status"] == "OK"
    assert (
        by.loc["R2", "Likely below safety on"] == "2026-03-07"
        and by.loc["R4", "Possible by"] == "day 6"
    )
    assert (
        by.loc["R3", "Likely below safety on"] == runout.DASH
        and by.loc["R3", "Possible by"] == runout.DASH
    )  # a dash, not None
    assert "None" not in frame.astype(str).to_numpy()
    assert all(
        len(str(v).split(".")[-1]) <= 1 for v in frame["Days of cover"] if v != runout.DASH
    )  # one decimal at most: 2.4, not 2.400000


def test_every_status_but_ok_has_a_colour_with_dark_text_and_ok_has_none():
    for label in (
        "Below safety now",
        "Urgent (within 7 days)",
        "Watch (within 30 days)",
        "Possible (within 30 days)",
    ):
        style = runout.status_style(label)
        assert (
            "background-color: #" in style and "color: #1f2937" in style
        )  # readable in light and dark mode
    assert runout.status_style("OK") == "" and set(runout.STATUS_LABELS.values()) - set(
        runout.STATUS_COLOURS
    ) == {"OK"}
