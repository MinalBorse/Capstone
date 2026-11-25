# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
The logistics data of the generator: two new columns on deliveries (carrier, delivery_date) and two optional incidents (I8 a slower carrier, I9 a dearer carrier). The most important test is the
FIRST one: adding them must have changed NO existing value, because every result of the project rests on these datasets. The totals below were read from the dev and held-out files made by the generator
BEFORE the change (7,608 and 7,580 deliveries); the regeneration with the new generator also matched every existing table, column and value and every answer key (see docs/README_full.md section 12x).
"""

import pandas as pd
import pytest

from datasets.ebike import catalog as cat
from datasets.ebike import generate


def deliveries(tables):
    return tables["deliveries"]


@pytest.mark.parametrize(
    "dataset,seed,rows,freight,qty",
    [("dev", 42, 7608, 44012.59, 125576), ("heldout", 7, 7580, 43892.63, 125232)],
)
def test_adding_the_carrier_columns_changed_no_existing_delivery_value(
    dataset, seed, rows, freight, qty
):
    tables, key = generate.simulate(dataset, seed)
    d = deliveries(tables)
    assert (len(d), round(float(d["freight_cost"].sum()), 2), int(d["qty_shipped"].sum())) == (
        rows,
        freight,
        qty,
    )
    assert len(key) == 5 and {r["incident_type"] for r in key} == {
        "SUPPLIER_LEADTIME_DRIFT",
        "SCRAP_SPIKE",
        "DEMAND_SURGE",
        "PRICE_JUMP",
        "MASTER_DATA_LEADTIME",
    }  # no logistics incident in the practice plans


def test_every_delivery_has_a_carrier_from_its_customer_and_a_transit_of_the_carriers_usual_days_give_or_take_one():
    tables, _ = generate.simulate("dev", 42)
    d = deliveries(tables).merge(
        tables["sales_orders"][["sales_order_id", "customer_id"]], on="sales_order_id"
    )
    assert set(d["carrier"]) == set(generate.CARRIERS)
    assert (
        d["carrier"] == d["customer_id"].map(lambda c: generate.CARRIERS[int(c[1:]) % 3])
    ).all()  # one carrier per customer
    transit = (pd.to_datetime(d["delivery_date"]) - pd.to_datetime(d["ship_date"])).dt.days
    for carrier, base in generate.BASE_TRANSIT.items():
        t = transit[d["carrier"] == carrier]
        assert t.min() >= max(1, base - 1) and t.max() <= base + 1 and abs(t.mean() - base) < 0.2, (
            carrier
        )


def plan_with(**incidents):
    return {**cat.INCIDENT_PLANS["dev"], **incidents}


def window(key, incident_id):
    row = next(r for r in key if r["incident_id"] == incident_id)
    return row, pd.Timestamp(row["start_date"]), pd.Timestamp(row["window_end"])


def test_incident_8_makes_one_carrier_exactly_three_days_slower_inside_its_window_and_changes_nothing_else():
    base, _ = generate.simulate("dev", 42)
    tables, key = generate.simulate(
        "dev", 42, plan_with(I8={"carrier": "CR2", "from_day": 100, "to_day": 140, "extra_days": 3})
    )
    a, b = deliveries(base), deliveries(tables)
    assert (
        a["freight_cost"].tolist() == b["freight_cost"].tolist()
        and a["ship_date"].tolist() == b["ship_date"].tolist()
    )  # nothing but the delivery date moves
    row, start, end = window(key, "I8")
    ship = pd.to_datetime(b["ship_date"])
    inside = (b["carrier"] == "CR2") & (ship >= start) & (ship <= end)
    moved = (pd.to_datetime(b["delivery_date"]) - pd.to_datetime(a["delivery_date"])).dt.days
    assert (moved[inside] == 3).all() and (moved[~inside] == 0).all() and inside.sum() > 50
    assert (
        row["incident_type"],
        row["expected_alert_type"],
        row["entities"],
        row["department"],
    ) == ("CARRIER_DELAY", "CARRIER_DELAY", "CR2", "Logistics") and (end - start).days == 40


def test_incident_9_raises_the_freight_per_unit_of_one_carrier_by_the_factor_inside_its_window_and_changes_nothing_else():
    base, _ = generate.simulate("dev", 42)
    tables, key = generate.simulate(
        "dev", 42, plan_with(I9={"carrier": "CR3", "from_day": 100, "to_day": 140, "factor": 1.3})
    )
    a, b = deliveries(base), deliveries(tables)
    assert (
        a["delivery_date"].tolist() == b["delivery_date"].tolist()
        and a["qty_shipped"].tolist() == b["qty_shipped"].tolist()
    )
    row, start, end = window(key, "I9")
    ship = pd.to_datetime(b["ship_date"])
    inside = (b["carrier"] == "CR3") & (ship >= start) & (ship <= end)
    ratio = b.loc[inside, "freight_cost"].sum() / a.loc[inside, "freight_cost"].sum()
    assert (
        abs(ratio - 1.3) < 0.005
        and (b.loc[~inside, "freight_cost"] == a.loc[~inside, "freight_cost"]).all()
        and inside.sum() > 50
    )
    assert (row["incident_type"], row["expected_alert_type"], row["entities"]) == (
        "FREIGHT_JUMP",
        "FREIGHT_COST_JUMP",
        "CR3",
    )


def test_the_new_incidents_do_not_change_any_other_table():
    base, _ = generate.simulate("dev", 42)
    tables, _ = generate.simulate(
        "dev",
        42,
        plan_with(
            I8={"carrier": "CR1", "from_day": 50, "to_day": 90, "extra_days": 2},
            I9={"carrier": "CR2", "from_day": 200, "to_day": 240, "factor": 1.2},
        ),
    )
    for name in base:
        if name != "deliveries":
            assert isinstance(base[name], pd.DataFrame) and base[name].equals(tables[name]), name
