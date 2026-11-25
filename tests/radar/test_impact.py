# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
The impact chain: vendor -> materials -> products (through every level of the bill of materials) -> open customer orders -> customers.
The expected numbers were WORKED OUT ON PAPER. The tests that matter most: the Purchasing view never contains a customer, and nothing after the as-of day can change the result.

THE SMALL FACTORY (as of 2026-03-01)
    bill of materials   F1 needs 2 x S1 and 1 x R9;  S1 needs 3 x R1 and 1 x R2;  F2 needs R5;  F3 needs R1 and R5
    so one F1 needs  S1 2,  R9 1,  R1 2*3 = 6,  R2 2*1 = 2
    vendors             V1 supplies R1 and R2;  V2 supplies R5 and R9;  V3 supplies nothing that is used
    customer orders     O1 C1 F1 10 open | O2 C2 F1 20 shipped 20 days ago | O3 C1 F3 5, 2 shipped, so 3 open | O4 C3 F2 7 open
                        O5 C2 F1 4 placed AFTER the as-of day | O6 C3 F1 6 shipped AFTER the as-of day, so still open on the as-of day
"""

import pandas as pd
import pytest

from radar import desk, impact
from radar.context import RadarContext

AS_OF = pd.Timestamp("2026-03-01")
D = pd.Timestamp
PURCHASER = RadarContext("maria", "Maria Keller", "steward", "Purchasing")
PLANNER = RadarContext("lena", "Lena Roth", "analyst", "Logistics")
PRODUCER = RadarContext("paul", "Paul Wolf", "analyst", "Production")
ADMIN = RadarContext("root", "Admin", "admin", "All")


def world(extra_orders=(), extra_deliveries=(), drop=()):
    orders = [
        ("O1", "C1", "F1", 10, D("2026-02-01"), D("2026-03-10")),
        ("O2", "C2", "F1", 20, D("2026-02-01"), D("2026-02-25")),
        ("O3", "C1", "F3", 5, D("2026-02-10"), D("2026-03-12")),
        ("O4", "C3", "F2", 7, D("2026-02-12"), D("2026-03-15")),
        ("O6", "C3", "F1", 6, D("2026-02-05"), D("2026-03-04")),
        *extra_orders,
    ]
    deliveries = [
        ("D2", "O2", D("2026-02-20"), 20),
        ("D3", "O3", D("2026-02-25"), 2),
        ("D6", "O6", D("2026-03-10"), 6),
        *extra_deliveries,
    ]
    return {
        "bom": pd.DataFrame(
            [
                ("F1", "S1", 2.0, 1),
                ("F1", "R9", 1.0, 1),
                ("S1", "R1", 3.0, 2),
                ("S1", "R2", 1.0, 2),
                ("F2", "R5", 1.0, 1),
                ("F3", "R1", 1.0, 1),
                ("F3", "R5", 1.0, 1),
            ],
            columns=["parent_material_id", "child_material_id", "qty_per_parent", "level"],
        ),
        "info_records": pd.DataFrame(
            [("V1", "R1"), ("V1", "R2"), ("V2", "R5"), ("V2", "R9")],
            columns=["vendor_id", "material_id"],
        ),
        "vendors": pd.DataFrame(
            {
                "vendor_id": ["V1", "V2", "V3"],
                "vendor_name": ["One", "Two", "Three"],
                "country": ["DE"] * 3,
            }
        ),
        "sales_orders": pd.DataFrame(
            [o for o in orders if o[0] not in drop],
            columns=[
                "sales_order_id",
                "customer_id",
                "material_id",
                "qty",
                "order_date",
                "requested_date",
            ],
        ),
        "deliveries": pd.DataFrame(
            deliveries, columns=["delivery_id", "sales_order_id", "ship_date", "qty_shipped"]
        ),
        "customers": pd.DataFrame(
            {
                "customer_id": ["C1", "C2", "C3"],
                "customer_name": ["Alpha GmbH", "Beta AG", "Gamma KG"],
            }
        ),
        "production_orders": pd.DataFrame(
            {
                "order_id": ["P-1", "P-2", "P-3"],
                "material_id": ["F1", "F2", "F3"],
                "plant_id": ["P1", "P1", "P2"],
            }
        ),
    }


# ---------------------------------------------------------------- the bill of materials
def test_the_closure_goes_through_every_level_and_multiplies_the_quantities():
    assert impact.bom_closure(world(), "F1") == {
        "S1": 2.0,
        "R9": 1.0,
        "R1": 6.0,
        "R2": 2.0,
    }  # 2 x S1, then 2 x 3 R1 and 2 x 1 R2
    assert impact.bom_closure(world(), "F3") == {"R1": 1.0, "R5": 1.0}
    assert impact.bom_closure(world(), "R1") == {}  # a raw material has nothing below it


def test_a_material_on_two_paths_is_added_up_and_a_loop_in_the_data_cannot_run_for_ever():
    t = world()
    t["bom"] = pd.concat(
        [
            t["bom"],
            pd.DataFrame([("F1", "R1", 5.0, 1), ("S1", "F1", 1.0, 2)], columns=t["bom"].columns),
        ],
        ignore_index=True,
    )  # R1 is also needed directly (5), and S1 points back at F1
    closure = impact.bom_closure(t, "F1")
    assert (
        closure["R1"] == 6.0 + 5.0 and "F1" not in closure
    )  # 11 R1 in total; the loop back to F1 is ignored


# ---------------------------------------------------------------- open orders
def test_an_order_is_open_when_not_fully_shipped_on_the_as_of_day_and_what_happens_later_is_not_known():
    open_ = impact.open_orders(world(), AS_OF).set_index("sales_order_id")
    assert sorted(open_.index) == ["O1", "O3", "O4", "O6"]  # O2 was shipped in full on 2026-02-20
    assert open_.loc["O3", "qty_open"] == 3  # 5 ordered, 2 shipped
    assert (
        open_.loc["O6", "qty_open"] == 6
    )  # it ships on 2026-03-10: unknown on 2026-03-01, so still open
    assert (
        "O5"
        not in impact.open_orders(
            world(extra_orders=[("O5", "C2", "F1", 4, D("2026-03-05"), D("2026-03-20"))]), AS_OF
        )["sales_order_id"].tolist()
    )  # placed after the as-of day


# ---------------------------------------------------------------- the chain
def test_vendor_one_exposes_two_products_and_the_open_orders_behind_them_exactly():
    r = impact.impact_of_vendor(world(), AS_OF, "V1", with_runout=False)
    by = {p["product"]: p for p in r["products"]}
    assert set(by) == {"F1", "F3"}  # F2 does not use R1 or R2
    assert (
        by["F1"]["uses"] == ["R1", "R2"]
        and by["F1"]["per_unit"] == {"R1": 6.0, "R2": 2.0}
        and by["F1"]["materials_in_product"] == 4
    )
    assert (
        by["F1"]["open_orders"],
        by["F1"]["open_units"],
        by["F1"]["customers"],
        by["F1"]["earliest_due"],
    ) == (2, 16, 2, "2026-03-04")  # O1 (10) and O6 (6): C1 and C3
    assert (by["F3"]["open_orders"], by["F3"]["open_units"], by["F3"]["customers"]) == (
        1,
        3,
        1,
    )  # O3: 5 - 2 shipped
    assert r["totals"] == {"products": 2, "orders": 3, "units": 19, "customers": 2}
    assert [
        (c["customer_id"], c["orders"], c["units"], c["customer_name"]) for c in r["customers"]
    ] == [("C1", 2, 13, "Alpha GmbH"), ("C3", 1, 6, "Gamma KG")]  # C1: O1 + O3 = 13 units


def test_vendor_two_exposes_three_products_and_four_open_orders():
    r = impact.impact_of_vendor(world(), AS_OF, "V2", with_runout=False)
    assert {p["product"] for p in r["products"]} == {
        "F1",
        "F2",
        "F3",
    }  # F1 through R9, F2 and F3 through R5
    assert r["totals"] == {
        "products": 3,
        "orders": 4,
        "units": 26,
        "customers": 2,
    }  # 10 + 6 + 7 + 3 units; C1 and C3


def test_an_unknown_vendor_and_a_vendor_nobody_depends_on_get_clear_answers():
    assert (
        impact.impact_as_text(impact.impact_of_vendor(world(), AS_OF, "V9", with_runout=False))
        == "ERROR: there is no vendor 'V9'."
    )
    assert "supplies nothing" in impact.impact_as_text(
        impact.impact_of_vendor(world(), AS_OF, "V3", with_runout=False)
    )


def test_nothing_after_the_as_of_day_can_change_the_chain():
    """No peeking: an order placed later, and the delivery that comes later, must not change the answer for the as-of day."""
    base = impact.impact_of_vendor(world(), AS_OF, "V1", with_runout=False)
    later_order = world(extra_orders=[("O5", "C2", "F1", 4, D("2026-03-05"), D("2026-03-20"))])
    never_shipped = world()
    never_shipped["deliveries"] = never_shipped["deliveries"][
        never_shipped["deliveries"]["sales_order_id"] != "O6"
    ]  # O6 never ships at all
    assert impact.impact_of_vendor(later_order, AS_OF, "V1", with_runout=False) == base
    assert impact.impact_of_vendor(never_shipped, AS_OF, "V1", with_runout=False) == base


# ---------------------------------------------------------------- the link to the run-out projection
def fake_runout(monkeypatch):
    rows = [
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
    monkeypatch.setattr(impact.runout, "runout_rows", lambda tables, as_of: rows)


def test_the_shortage_date_and_the_orders_due_on_or_after_it(monkeypatch):
    fake_runout(monkeypatch)
    by = {p["product"]: p for p in impact.impact_of_vendor(world(), AS_OF, "V1")["products"]}
    # F1 is made at P1: R1 is urgent (day 5 = 2026-03-06), R2 is fine. Of its open orders, O1 is due 03-10 (on or after) and O6 is due 03-04 (before).
    assert (
        by["F1"]["shortage_date"],
        by["F1"]["shortage_kind"],
        by["F1"]["orders_due_after_shortage"],
        by["F1"]["units_due_after_shortage"],
    ) == ("2026-03-06", "likely", 1, 10)
    assert by["F1"]["weakest_stock"] == {"material": "R1", "plant": "P1", "status": "urgent"}
    # F3 is made at P2, where R1 is already below safety: the shortage date is the as-of day, so its one open order (due 03-12) counts
    assert (by["F3"]["shortage_date"], by["F3"]["orders_due_after_shortage"]) == ("2026-03-01", 1)


def test_a_possible_shortage_is_labelled_possible_and_a_fine_stock_has_no_date(monkeypatch):
    fake_runout(monkeypatch)
    by = {p["product"]: p for p in impact.impact_of_vendor(world(), AS_OF, "V2")["products"]}
    assert (by["F2"]["shortage_kind"], by["F2"]["shortage_date"]) == (
        "possible",
        "2026-03-10",
    )  # R5 at P1: possible by day 9
    assert (
        by["F1"]["shortage_date"] is None and by["F1"]["weakest_stock"] is None
    )  # R9 has no stock row


def test_the_text_says_likely_or_could_and_never_promises_a_late_delivery(monkeypatch):
    fake_runout(monkeypatch)
    text = impact.impact_as_text(impact.impact_of_vendor(world(), AS_OF, "V1"), "customer")
    assert text.startswith(
        "Vendor V1 supplies R1, R2. It is used by 2 products (F1, F3). 3 open customer orders (19 units) from 2 customers depend on it."
    )
    assert (
        "R1 at P1 is likely to be below safety on 2026-03-06; 1 of those orders (10 units) are due on or after that date"
        in text
    )
    assert "1 order)" in text and "1 orders" not in text  # the plural is right
    assert "does not predict late deliveries" in text


# ---------------------------------------------------------------- who sees what
def customer_words(text):
    return [
        w
        for w in (
            "C1",
            "C2",
            "C3",
            "Alpha",
            "Beta",
            "Gamma",
            "O1",
            "O3",
            "O6",
            "units",
            "open customer order",
        )
        if w in text
    ]


def test_the_product_view_for_purchasing_contains_no_customer_order_count_or_stock_data():
    text = impact.impact_as_text(
        impact.impact_of_vendor(world(), AS_OF, "V1", with_runout=False), "product"
    )
    assert customer_words(text) == [] and "below safety" not in text
    assert (
        "used by 2 products: F1, F3" in text
        and "R1, R2" in text
        and "that is 2 of its 4 materials" in text
    )
    frame = impact.product_frame(
        impact.impact_of_vendor(world(), AS_OF, "V1", with_runout=False), level="product"
    )
    assert list(frame.columns) == ["Product", "Uses", "Of its materials"]


def test_the_customer_view_has_the_customers_and_the_columns_for_orders_and_shortage(monkeypatch):
    fake_runout(monkeypatch)
    r = impact.impact_of_vendor(world(), AS_OF, "V1")
    assert {
        "Open orders",
        "Open units",
        "Customers",
        "Shortage date",
        "Orders due after it",
    } <= set(impact.product_frame(r).columns)
    assert (
        impact.customer_frame(r)["Name"].tolist() == ["Alpha GmbH", "Gamma KG"]
        and len(impact.customer_frame(r, limit=1)) == 1
    )


def test_the_tool_gives_purchasing_the_product_view_logistics_and_admins_the_customer_view_and_production_nothing(
    monkeypatch,
):
    monkeypatch.setattr(desk, "_tables", lambda: world())
    monkeypatch.setattr(impact.runout, "runout_rows", lambda tables, as_of: [])
    purchasing = desk.get_impact_chain_impl(PURCHASER, "V1", "2026-03-01")
    assert customer_words(purchasing) == [] and "used by 2 products" in purchasing
    for who in (PLANNER, ADMIN):
        text = desk.get_impact_chain_impl(who, "V1", "2026-03-01")
        assert (
            "3 open customer orders (19 units) from 2 customers" in text and "C1 Alpha GmbH" in text
        )
    assert desk.get_impact_chain_impl(PRODUCER, "V1", "2026-03-01").startswith(
        "ERROR: this tool is for the Purchasing and Logistics departments"
    )
    assert (
        desk.get_impact_chain_impl(PLANNER, "V9", "2026-03-01") == "ERROR: there is no vendor 'V9'."
    )
    assert desk.get_impact_chain_impl(PLANNER, "V1", "not a date").startswith("ERROR")


def test_the_tool_is_offered_to_purchasing_and_logistics_and_not_to_production():
    from radar.departments import allowed_tools

    assert (
        "get_impact_chain" in allowed_tools("Purchasing")
        and "get_impact_chain" in allowed_tools("Logistics")
        and "get_impact_chain" in allowed_tools("All")
    )
    assert "get_impact_chain" not in allowed_tools("Production")
    assert pytest is not None
