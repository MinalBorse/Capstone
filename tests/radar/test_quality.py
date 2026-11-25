# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
The quality view: which BATCH is bad, from which vendor, which products. The expected numbers were WORKED OUT ON PAPER (as of 2026-06-30, window 30 days: from 2026-05-31 on):

    B1  3 orders of F1 at P1, 100 started each, 8 + 6 + 10 scrapped  -> 24 of 300 = 8.0%      vendor V1 / R1, one inspection lot with 4 defects in 50
    B2  3 orders of F2 at P2, 2 + 3 + 1 scrapped                      -> 6 of 300  = 2.0%      normal
    B3  2 orders only, 20 of 100 scrapped each                        -> too few orders to be a suspect (3 needed)
    B4  3 orders of F3 at P3, 6 scrapped each, no purchase order       -> 18 of 300 = 6.0%      suspect, vendor not found
    INIT  2 orders with 30 of 100 scrapped: the start-up batch has no vendor and is left out
    and one B1 order finishing AFTER the as-of day, one order not finished, and two older F1 orders (2 of 100 each, so F1 usually scraps 4 of 200 = 2.0%)
    orders finished in the window: 3 + 3 + 2 + 2 + 3 = 13
"""

import pandas as pd

from radar import desk, quality
from radar.context import RadarContext

AS_OF = pd.Timestamp("2026-06-30")
D = pd.Timestamp


def world(extra_orders=(), extra_po=()):
    cols = [
        "order_id",
        "material_id",
        "plant_id",
        "actual_finish",
        "qty_started",
        "qty_scrap",
        "key_batch_id",
    ]
    orders = [
        ("o1", "F1", "P1", D("2026-06-10"), 100, 8, "B1"),
        ("o2", "F1", "P1", D("2026-06-12"), 100, 6, "B1"),
        ("o3", "F1", "P1", D("2026-06-15"), 100, 10, "B1"),
        ("o4", "F2", "P2", D("2026-06-11"), 100, 2, "B2"),
        ("o5", "F2", "P2", D("2026-06-13"), 100, 3, "B2"),
        ("o6", "F2", "P2", D("2026-06-20"), 100, 1, "B2"),
        ("o7", "F2", "P2", D("2026-06-21"), 100, 20, "B3"),
        ("o8", "F2", "P2", D("2026-06-22"), 100, 20, "B3"),
        ("o9", "F3", "P3", D("2026-06-14"), 100, 6, "B4"),
        ("o10", "F3", "P3", D("2026-06-16"), 100, 6, "B4"),
        ("o11", "F3", "P3", D("2026-06-18"), 100, 6, "B4"),
        ("o12", "F1", "P1", D("2026-06-02"), 100, 30, "INIT"),
        ("o13", "F1", "P1", D("2026-06-03"), 100, 30, "INIT"),
        ("o14", "F1", "P1", D("2026-07-05"), 100, 50, "B1"),  # after the as-of day
        ("o15", "F1", "P1", pd.NaT, 100, 0, "B1"),  # not finished
        ("o16", "F1", "P1", D("2026-03-01"), 100, 2, "B0"),  # the usual F1 scrap
        ("o17", "F1", "P1", D("2026-04-01"), 100, 2, "B0"),
        *extra_orders,
    ]
    po = [
        ("B1", "V1", "R1", D("2026-05-01")),
        ("B2", "V2", "R2", D("2026-05-01")),
        ("B3", "V3", "R3", D("2026-05-01")),
        *extra_po,
    ]
    return {
        "production_orders": pd.DataFrame(orders, columns=cols),
        "purchase_orders": pd.DataFrame(
            po, columns=["batch_id", "vendor_id", "material_id", "order_date"]
        ),
        "inspection_lots": pd.DataFrame(
            [("B1", D("2026-04-20"), 50, 4)],
            columns=["batch_id", "inspection_date", "sample_size", "defects_found"],
        ),
    }


def test_the_bad_batch_and_the_batch_without_a_vendor_are_the_suspects_with_the_numbers_worked_out_on_paper():
    rows = quality.suspects(world(), AS_OF)
    assert [
        (
            r["batch_id"],
            r["vendor_id"],
            r["material_id"],
            r["orders"],
            r["started"],
            r["scrapped"],
            r["scrap"],
        )
        for r in rows
    ] == [("B1", "V1", "R1", 3, 300, 24, 0.08), ("B4", None, None, 3, 300, 18, 0.06)]
    assert (
        rows[0]["usual_scrap"] == 0.02
        and rows[0]["products"] == [("F1", "P1")]
        and (rows[0]["first_finish"], rows[0]["last_finish"]) == ("2026-06-10", "2026-06-15")
    )
    assert (
        rows[0]["lot"] == {"defects": 4, "sample": 50}
        and rows[1]["lot"] is None
        and rows[1]["usual_scrap"] is None
    )
    assert quality.orders_checked(world(), AS_OF) == 13


def test_a_normal_batch_a_batch_with_too_few_orders_and_the_start_up_batch_are_not_suspects():
    flagged = {r["batch_id"] for r in quality.suspects(world(), AS_OF)}
    assert (
        "B2" not in flagged and "B3" not in flagged and "INIT" not in flagged
    )  # 2% is normal; 2 orders are too few; INIT has no vendor
    assert {r["batch_id"] for r in quality.suspects(world(), AS_OF, min_orders=2)} == {
        "B1",
        "B3",
        "B4",
    }  # with 2 orders needed, B3 (20%) joins
    assert quality.suspects(world(), AS_OF, min_scrap=0.09) == []  # nothing reaches 9%


def test_nothing_after_the_as_of_day_can_change_the_suspects():
    """No peeking: an order finished later, an order not finished, and a purchase order placed later change nothing."""
    base = quality.suspects(world(), AS_OF)
    later = world(
        extra_orders=[("o20", "F3", "P3", D("2026-07-02"), 100, 60, "B4")],
        extra_po=[("B4", "V4", "R4", D("2026-07-01"))],
    )
    assert (
        quality.suspects(later, AS_OF) == base
    )  # the late order is invisible, and B4 still has no vendor on the as-of day


def test_the_text_gives_the_vendor_the_products_and_the_inspection_lot_and_says_it_proves_nothing():
    rows = quality.suspects(world(), AS_OF)
    text = quality.quality_as_text(rows, AS_OF, 13)
    assert text.startswith(
        "On 2026-06-30, 2 batches show a scrap rate of 5% or more in the production orders of the last 30 days (13 orders checked):"
    )
    assert (
        "- Batch B1 (V1 / R1): 3 orders, 24 of 300 pieces scrapped (8.0%, usually 2.0%), finished 2026-06-10 to 2026-06-15. Products: F1 at P1. Its inspection lot found 4 defects in 50 pieces (8.0%)."
        in text
    )
    assert (
        "- Batch B4 (vendor not found): 3 orders, 18 of 300 pieces scrapped (6.0%), finished 2026-06-14 to 2026-06-18. Products: F3 at P3. It has no inspection lot on file."
        in text
    )
    assert "does not prove the vendor caused it" in text
    assert quality.quality_as_text([], AS_OF, 13).startswith(
        "On 2026-06-30 no batch shows a scrap rate of 5% or more"
    )
    assert "1 batch show" in quality.quality_as_text(rows[:1], AS_OF, 13)


def test_the_table_has_plain_column_names():
    frame = quality.quality_frame(quality.suspects(world(), AS_OF))
    assert list(frame.columns) == [
        "Batch",
        "Vendor",
        "Material",
        "Orders",
        "Pieces started",
        "Pieces scrapped",
        "Scrap rate",
        "Usual scrap",
        "Products",
        "Inspection lot",
    ]
    assert (
        frame.loc[0, "Inspection lot"] == "4 of 50"
        and frame.loc[1, "Vendor"] == "-"
        and frame.loc[0, "Products"] == "F1 at P1"
    )


def test_the_tool_is_for_production_purchasing_and_admins_only(monkeypatch):
    monkeypatch.setattr(desk, "_tables", lambda: world())
    for department in ("Production", "Purchasing", "All"):
        assert "Batch B1 (V1 / R1)" in desk.get_quality_view_impl(
            RadarContext("x", "X", "analyst", department), "2026-06-30"
        )
    assert desk.get_quality_view_impl(
        RadarContext("x", "X", "analyst", "Logistics"), "2026-06-30"
    ).startswith("ERROR")
    assert desk.get_quality_view_impl(
        RadarContext("x", "X", "analyst", "Production"), "not a date"
    ).startswith("ERROR")
    from radar.departments import allowed_tools

    assert (
        "get_quality_view" in allowed_tools("Production")
        and "get_quality_view" in allowed_tools("Purchasing")
        and "get_quality_view" not in allowed_tools("Logistics")
    )


def test_the_real_practice_factory_shows_its_planted_bad_batch_while_it_is_being_used_and_nothing_long_after():
    """The practice factory plants one bad batch of R08 from V06 (batch BR08P20209); seven production orders of F03 used it between 2026-02-21 and 2026-03-03 (scrap 5.5% to 8.7% each: 45 of 636 pieces, 7.1%, against a usual 2.0%)."""
    from radar import config, db, detectors

    tables = detectors.prepare(db.load_tables(config.EBIKE_DB_PATH))
    during = quality.suspects(tables, D("2026-03-05"))
    assert [(r["batch_id"], r["vendor_id"], r["material_id"], r["orders"]) for r in during] == [
        ("BR08P20209", "V06", "R08", 7)
    ]
    assert (
        (during[0]["scrap"], during[0]["usual_scrap"], during[0]["scrapped"], during[0]["started"])
        == (0.0708, 0.0203, 45, 636)
        and during[0]["products"] == [("F03", "P2")]
        and during[0]["lot"] == {"defects": 4, "sample": 50}
    )
    assert quality.suspects(tables, D("2026-06-30")) == []
