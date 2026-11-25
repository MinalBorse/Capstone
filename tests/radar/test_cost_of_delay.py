# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
The cost of delay. The expected numbers were WORKED OUT ON PAPER from the small factory of test_impact.py (as of 2026-03-01):

    standard cost of one good F1 unit: finished orders p1 = 1500 / 100 = 15.0 and p2 = 900 / 50 = 18.0 (p3 finishes AFTER the as-of day and p4 made no good unit: both are left out)
        -> mean 16.5            F3: 1200 / 40 = 30.0            F2 has no finished order: no cost data
    vendor V1 exposes F1 (16 open units: O1 10 + O6 6) and F3 (3 open units):   16 x 16.5 + 3 x 30 = 264 + 90 = 354.00 AT COST
    delay 7 days, penalty 1% a day, carrying 10% a year:  penalty 354 x 0.01 x 7 = 24.78   carrying 354 x 0.10 x 7 / 365 = 0.6789 -> 0.68   together 25.46
    only the orders due on or after the projected shortage (the run-out rows of test_impact): F1 10 units (O1) and F3 3 units:  165 + 90 = 255.00
"""

import pandas as pd

from radar import cost_of_delay as cod
from radar import desk
from radar.context import RadarContext
from tests.radar.test_impact import AS_OF, D, fake_runout, world

LOGISTICS_MANAGER = RadarContext("lena", "Lena Roth", "manager", "Logistics")
LOGISTICS_ANALYST = RadarContext("lars", "Lars Vogt", "analyst", "Logistics")
ADMIN = RadarContext("root", "Admin", "admin", "All")


def tables():
    t = world()
    t["production_orders"] = pd.DataFrame(
        [
            ("p1", "F1", "P1", D("2026-02-01"), 100),
            ("p2", "F1", "P1", D("2026-02-10"), 50),
            ("p3", "F1", "P1", D("2026-03-05"), 100),  # after the as-of day
            ("p4", "F1", "P1", D("2026-02-15"), 0),  # no good unit
            ("p5", "F3", "P2", D("2026-02-20"), 40),
            ("p6", "F2", "P1", pd.NaT, 0),  # not finished: F2 has no cost data
        ],
        columns=["order_id", "material_id", "plant_id", "actual_finish", "qty_good"],
    )
    t["production_costs"] = pd.DataFrame(
        [
            ("p1", 1000.0, 300.0, 200.0),
            ("p2", 600.0, 200.0, 100.0),
            ("p3", 9000.0, 0.0, 0.0),
            ("p4", 500.0, 0.0, 0.0),
            ("p5", 900.0, 200.0, 100.0),
            ("p6", 1.0, 1.0, 1.0),
        ],
        columns=["order_id", "material_cost", "labour_cost", "machine_cost"],
    )
    return t


def test_the_standard_unit_cost_is_the_mean_of_the_finished_orders_before_the_as_of_day():
    assert cod.standard_unit_costs(tables(), AS_OF) == {
        "F1": 16.5,
        "F3": 30.0,
    }  # not p3 (later), not p4 (no good unit), no F2 (nothing finished)


def test_only_the_last_twenty_finished_orders_count():
    orders = pd.DataFrame(
        {
            "order_id": [f"q{n:02d}" for n in range(1, 23)],
            "material_id": "F9",
            "plant_id": "P1",
            "actual_finish": [D("2026-01-01") + pd.Timedelta(days=n) for n in range(1, 23)],
            "qty_good": 10,
        }
    )
    costs = pd.DataFrame(
        {
            "order_id": orders["order_id"],
            "material_cost": [n * 10.0 for n in range(1, 23)],
            "labour_cost": 0.0,
            "machine_cost": 0.0,
        }
    )  # unit cost n
    assert cod.standard_unit_costs(
        {"production_orders": orders, "production_costs": costs}, D("2026-03-01")
    ) == {"F9": 12.5}  # the mean of 3 to 22: orders 1 and 2 are older than the last 20


def test_the_value_at_cost_of_vendor_one_and_the_cost_of_waiting_are_the_numbers_worked_out_on_paper():
    r = cod.estimate(
        tables(), AS_OF, "V1", delay_days=7, penalty_pct_per_day=1.0, carrying_pct_per_year=10.0
    )
    assert [(p["product"], p["units"], p["unit_cost"], p["value"]) for p in r["products"]] == [
        ("F1", 16, 16.5, 264.0),
        ("F3", 3, 30.0, 90.0),
    ]
    assert (
        r["totals"]
        == {"units": 19, "value": 354.0, "penalty": 24.78, "carrying": 0.68, "cost": 25.46}
        and r["no_cost_data"] == []
    )


def test_without_rates_there_is_a_value_and_no_cost_of_waiting():
    r = cod.estimate(tables(), AS_OF, "V1")
    assert r["totals"]["value"] == 354.0 and r["totals"]["cost"] == 0.0
    assert "No penalty or carrying rate was given" in cod.estimate_as_text(
        r
    ) and "If every one of them" not in cod.estimate_as_text(r)


def test_a_product_without_cost_data_is_named_and_not_valued():
    r = cod.estimate(tables(), AS_OF, "V2")  # V2 feeds F1, F2 and F3; F2 has no finished order
    assert r["no_cost_data"] == ["F2"] and r["totals"]["value"] == 354.0
    assert "No cost data for F2: they are not valued." in cod.estimate_as_text(r)


def test_the_smaller_scope_counts_only_orders_due_on_or_after_the_projected_shortage(monkeypatch):
    fake_runout(monkeypatch)
    r = cod.estimate(tables(), AS_OF, "V1", scope="after_shortage")
    assert [(p["product"], p["units"], p["value"]) for p in r["products"]] == [
        ("F1", 10, 165.0),
        ("F3", 3, 90.0),
    ] and r["totals"]["value"] == 255.0


def test_nothing_after_the_as_of_day_changes_the_value():
    """No peeking: p3 (finished after the as-of day, with a huge cost) and an order placed later change nothing."""
    base = cod.estimate(tables(), AS_OF, "V1")
    later = tables()
    later["sales_orders"] = pd.concat(
        [
            later["sales_orders"],
            pd.DataFrame(
                [("O5", "C2", "F1", 4, D("2026-03-05"), D("2026-03-20"))],
                columns=later["sales_orders"].columns,
            ),
        ],
        ignore_index=True,
    )
    assert cod.estimate(later, AS_OF, "V1") == base


def test_the_text_says_at_cost_an_upper_bound_and_that_the_rates_are_the_users():
    text = cod.estimate_as_text(cod.estimate(tables(), AS_OF, "V1", 7, 1.0, 10.0))
    assert text.startswith(
        "Vendor V1 on 2026-03-01: the open customer orders that depend on it are worth 354.00 AT COST (19 units: F1 16 units at 16.50, F3 3 units at 30.00)."
    )
    assert (
        "If every one of them were delayed by 7 days: a penalty of 1% of the value per day would cost 24.78, and carrying cost at 10% a year 0.68, together 25.46."
        in text
    )
    assert (
        "customer orders have no price" in text
        and "not a forecast" in text
        and "The rates are yours" in text
    )
    assert (
        cod.estimate_as_text(cod.estimate(tables(), AS_OF, "V9"))
        == "ERROR: there is no vendor 'V9'."
    )
    assert list(cod.estimate_frame(cod.estimate(tables(), AS_OF, "V1")).columns) == [
        "Product",
        "Open units",
        "Cost per unit",
        "Value at cost",
    ]


def test_the_tool_is_for_logistics_managers_stewards_and_admins_and_checks_every_input(monkeypatch):
    monkeypatch.setattr(desk, "_tables", lambda: tables())
    for who in (LOGISTICS_MANAGER, ADMIN):
        assert "worth 354.00 AT COST" in desk.estimate_delay_cost_impl(
            who, "V1", 7, 1.0, 10.0, "all", "2026-03-01"
        )
    assert (
        desk.estimate_delay_cost_impl(LOGISTICS_ANALYST, "V1", as_of="2026-03-01")
        == "ERROR: only managers, stewards and admins may see costs."
    )
    for department in ("Purchasing", "Production"):
        assert desk.estimate_delay_cost_impl(
            RadarContext("x", "X", "manager", department), "V1", as_of="2026-03-01"
        ).startswith("ERROR: this tool is for the Logistics department")
    for bad in (
        {"delay_days": -1},
        {"delay_days": 400},
        {"penalty_pct_per_day": 150.0},
        {"carrying_pct_per_year": -1.0},
        {"scope": "everything"},
        {"as_of": "not a date"},
    ):
        assert desk.estimate_delay_cost_impl(
            LOGISTICS_MANAGER, "V1", **{"as_of": "2026-03-01", **bad}
        ).startswith("ERROR"), bad
    from radar.departments import allowed_tools

    assert "estimate_delay_cost" in allowed_tools(
        "Logistics"
    ) and "estimate_delay_cost" in allowed_tools("All")
    assert "estimate_delay_cost" not in allowed_tools(
        "Purchasing"
    ) and "estimate_delay_cost" not in allowed_tools("Production")
