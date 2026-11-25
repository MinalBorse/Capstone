# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
The three logistics rules. The expected answers were WORKED OUT ON PAPER (as of 2026-03-01; the recent window is the last 14 days, from 2026-02-16; the baseline is the 90 days before it, from 2025-12-01):

    CARRIER_DELAY   CR1: 30 baseline deliveries of 2 days and 10 recent of 3 days -> 3.0 - 2.0 = 1.0 day, exactly the line: alert (warn)
                    CR2: 10 recent deliveries, nine of 3 days and one of 2 -> 2.9 - 2.0 = 0.9: no alert     CR3: only 9 recent deliveries: no alert
                    CR4: recent 6 days against 2 -> +4.0 days: alert (urgent: at least 3 days)      CR5: only 29 baseline deliveries: no alert
    FREIGHT_COST_JUMP  0.10 a unit in the baseline: recent 0.12 is +20% (alert), recent 0.11 is +10% (none)
    BACKLOG_AGE     stale means an open order of 14 days or more (placed on or before 2026-02-15); an alert needs 3 of them AND at least half of ALL stale orders
"""

import pandas as pd

from radar import desk, detectors, logistics_alerts
from radar.alerts import Alert
from radar.context import RadarContext

AS_OF = pd.Timestamp("2026-03-01")
D = pd.Timestamp


def delivery_rows(carrier, n, delivered, transit, shipped=None, freight_per_100=10.0):
    """n deliveries of 100 units: delivered on the given day, `transit` days after shipping (so shipped = delivered - transit) unless `shipped` is given."""
    rows = []
    for i in range(n):
        day = D(delivered) - pd.Timedelta(days=i % 5)
        ship = (
            D(shipped) - pd.Timedelta(days=i % 5) if shipped else day - pd.Timedelta(days=transit)
        )
        rows.append(
            (
                f"{carrier}-{delivered}-{i}-{transit}",
                f"S{carrier}{delivered}{i}",
                ship,
                100,
                freight_per_100,
                carrier,
                ship + pd.Timedelta(days=transit),
            )
        )
    return rows


def world(delivery=(), orders=(), shipments=()):
    cols = [
        "delivery_id",
        "sales_order_id",
        "ship_date",
        "qty_shipped",
        "freight_cost",
        "carrier",
        "delivery_date",
    ]
    so = [
        (f"O{i}", c, "F1", 5, D(day), D(day) + pd.Timedelta(days=7))
        for i, (c, day) in enumerate(orders)
    ]
    ship = [
        (f"X{i}", f"O{i}", D(day), 5, 1.0, "CR1", D(day) + pd.Timedelta(days=2))
        for i, day in shipments
    ]  # shipments of the orders above, by order index
    frames = {
        "deliveries": pd.DataFrame(list(delivery) + ship, columns=cols),
        "sales_orders": pd.DataFrame(
            so,
            columns=[
                "sales_order_id",
                "customer_id",
                "material_id",
                "qty",
                "order_date",
                "requested_date",
            ],
        ),
        "customers": pd.DataFrame({"customer_id": ["C1", "C2", "C3", "C4", "C5"]}),
    }
    for column in ("order_date", "requested_date"):
        frames["sales_orders"][column] = pd.to_datetime(
            frames["sales_orders"][column]
        )  # an empty table must still hold dates, as the real one does
    return frames


def carrier_world():
    rows = []
    rows += delivery_rows("CR1", 30, "2026-01-20", 2) + delivery_rows("CR1", 10, "2026-02-25", 3)
    rows += (
        delivery_rows("CR2", 30, "2026-01-20", 2)
        + delivery_rows("CR2", 9, "2026-02-25", 3)
        + delivery_rows("CR2", 1, "2026-02-25", 2)
    )
    rows += delivery_rows("CR3", 30, "2026-01-20", 2) + delivery_rows("CR3", 9, "2026-02-25", 6)
    rows += delivery_rows("CR4", 30, "2026-01-20", 2) + delivery_rows("CR4", 10, "2026-02-25", 6)
    rows += delivery_rows("CR5", 29, "2026-01-20", 2) + delivery_rows("CR5", 10, "2026-02-25", 6)
    rows += delivery_rows(
        "CR2", 5, "2026-03-09", 10, shipped="2026-02-27"
    )  # delivered AFTER the as-of day: not known yet
    return world(delivery=rows)


def test_a_carrier_that_is_one_day_slower_raises_the_alert_and_the_near_misses_do_not():
    found = {a["entity"]: a for a in logistics_alerts.detect_carrier_delay(carrier_world(), AS_OF)}
    assert (
        set(found) == {"CR1", "CR4"}
    )  # CR2 is 0.9 over, CR3 has 9 recent deliveries, CR5 has 29 baseline deliveries, and CR2's five late deliveries are not known yet
    assert (found["CR1"]["severity"], found["CR4"]["severity"]) == ("warn", "urgent")
    assert (
        found["CR1"]["evidence"]["recent_days"] == 3.0
        and found["CR1"]["evidence"]["usual_days"] == 2.0
        and found["CR4"]["evidence"]["recent_deliveries"] == 10
    )
    assert (
        found["CR1"]["message"].startswith(
            "Carrier CR1 now takes 3.0 days to deliver, usually 2.0 (+1.0 days)."
        )
        and found["CR1"]["department"] == "Logistics"
    )


def freight_world(recent_per_100):
    rows = delivery_rows("CR1", 30, "2026-01-20", 2, freight_per_100=10.0) + delivery_rows(
        "CR1", 10, "2026-02-25", 2, freight_per_100=recent_per_100
    )
    return world(delivery=rows)


def test_a_freight_cost_of_twenty_percent_more_per_unit_raises_the_alert_and_ten_percent_does_not():
    twenty = logistics_alerts.detect_freight_jump(freight_world(12.0), AS_OF)
    assert (
        [a["entity"] for a in twenty] == ["CR1"]
        and twenty[0]["evidence"]["recent_per_unit"] == 0.12
        and twenty[0]["evidence"]["usual_per_unit"] == 0.1
    )
    assert (
        twenty[0]["message"] == "Carrier CR1 now charges 0.120 per unit, usually 0.100 (+20%)."
        and twenty[0]["severity"] == "warn"
    )
    assert logistics_alerts.detect_freight_jump(freight_world(11.0), AS_OF) == []
    assert (
        logistics_alerts.detect_freight_jump(freight_world(13.0), AS_OF)[0]["severity"] == "urgent"
    )  # +30% is twice the line


def test_a_backlog_needs_three_stale_orders_and_half_of_all_stale_orders():
    orders = (
        [("C1", "2026-02-10")] * 3 + [("C2", "2026-02-10")] + [("C3", "2026-02-16")]
    )  # C1 3 stale, C2 1 stale, C3's order is 13 days old: not stale
    counts = logistics_alerts.stale_orders_by_customer(world(orders=orders), AS_OF)
    assert counts.to_dict() == {
        "C1": 3,
        "C2": 1,
        "C3": 0,
        "C4": 0,
        "C5": 0,
    }  # every customer is there, zeros included
    found = logistics_alerts.detect_backlog_age(world(orders=orders), AS_OF)
    assert [a["entity"] for a in found] == ["C1"] and found[0]["evidence"] == {
        "customer": "C1",
        "stale_orders": 3,
        "oldest_days": 19,
        "all_stale_orders": 4,
    }
    assert "75% of all the orders waiting that long" in found[0]["message"]


def test_the_line_is_exactly_fourteen_days_and_exactly_half():
    assert (
        logistics_alerts.stale_orders_by_customer(
            world(orders=[("C1", "2026-02-15"), ("C1", "2026-02-16")]), AS_OF
        )["C1"]
        == 1
    )  # 14 days is stale, 13 is not
    six = [("C1", "2026-02-10")] * 3 + [("C2", "2026-02-10")] * 3
    assert sorted(
        a["entity"] for a in logistics_alerts.detect_backlog_age(world(orders=six), AS_OF)
    ) == ["C1", "C2"]  # each is exactly half
    everybody = [(c, "2026-02-10") for c in ("C1", "C2", "C3") for _ in range(3)]
    assert (
        logistics_alerts.detect_backlog_age(world(orders=everybody), AS_OF) == []
    )  # a third each: a shortage that hits everybody is nobody's backlog


def test_nothing_after_the_as_of_day_changes_the_backlog():
    """No peeking: an order shipped on the as-of day is closed; one shipped the day after is still open; one placed later does not exist yet."""
    orders = [("C1", "2026-02-10")] * 4 + [("C1", "2026-03-02")]
    shipped_on_time = world(
        orders=orders, shipments=[(0, "2026-03-01")]
    )  # the first order ships on the as-of day: closed
    assert logistics_alerts.stale_orders_by_customer(shipped_on_time, AS_OF)["C1"] == 3
    shipped_later = world(
        orders=orders, shipments=[(0, "2026-03-02")]
    )  # it ships the day after: still open on the as-of day
    assert logistics_alerts.stale_orders_by_customer(shipped_later, AS_OF)["C1"] == 4


def test_a_dataset_without_carrier_columns_is_not_an_error_the_carrier_rules_stay_silent_and_the_text_says_why():
    t = carrier_world()
    t["deliveries"] = t["deliveries"].drop(columns=["carrier", "delivery_date"])
    assert logistics_alerts.has_carrier_data(t) is False
    assert (
        logistics_alerts.detect_carrier_delay(t, AS_OF) == []
        and logistics_alerts.detect_freight_jump(t, AS_OF) == []
    )
    assert (
        "no carrier data" in logistics_alerts.alerts_as_text([], AS_OF, t)
        and "regenerate the practice data" in logistics_alerts.alerts_as_text([], AS_OF, t)
        and "datasets/" not in logistics_alerts.alerts_as_text([], AS_OF, t)
    )


def test_the_three_rules_run_together_in_a_fixed_order_and_the_alert_model_accepts_their_types():
    t = carrier_world()
    t["sales_orders"] = pd.DataFrame(
        [(f"O{i}", "C1", "F1", 5, D("2026-02-10"), D("2026-02-17")) for i in range(3)],
        columns=[
            "sales_order_id",
            "customer_id",
            "material_id",
            "qty",
            "order_date",
            "requested_date",
        ],
    )
    t["customers"] = pd.DataFrame({"customer_id": ["C1", "C2"]})
    types = [a["alert_type"] for a in logistics_alerts.run_logistics_detectors(t, AS_OF)]
    assert types == [
        "CARRIER_DELAY",
        "CARRIER_DELAY",
        "BACKLOG_AGE",
    ]  # CR1 and CR4; no freight jump here (the freight is the same); the backlog of C1
    for alert in logistics_alerts.run_logistics_detectors(t, AS_OF):
        Alert(
            alert_id=f"{alert['alert_type']}:{alert['entity']}:2026-03-01",
            alert_type=alert["alert_type"],
            entity=alert["entity"],
            department=alert["department"],
            severity=alert["severity"],
            first_detected=alert["as_of"],
            message=alert["message"],
            evidence=alert["evidence"],
        )
    assert set(logistics_alerts.NEW_TYPES) <= set(detectors.DEPARTMENT_OF)


def test_the_text_and_the_table_for_people():
    t = carrier_world()
    alerts = logistics_alerts.detect_carrier_delay(t, AS_OF)
    text = logistics_alerts.alerts_as_text(alerts, AS_OF, t)
    assert (
        text.startswith("On 2026-03-01, 2 logistics rules fire:")
        and "- Carrier Delay (warn): Carrier CR1 now takes 3.0 days" in text
        and "does not say why" in text
    )
    assert logistics_alerts.alerts_as_text([], AS_OF, t).startswith(
        "On 2026-03-01 none of the three logistics rules fires"
    )
    assert list(logistics_alerts.alerts_frame(alerts).columns) == [
        "Rule",
        "About",
        "Severity",
        "What",
    ]


def test_the_tool_is_for_logistics_and_admins_only(monkeypatch):
    monkeypatch.setattr(desk, "_tables", lambda: carrier_world())
    for who in (
        RadarContext("lena", "Lena Roth", "analyst", "Logistics"),
        RadarContext("root", "Admin", "admin", "All"),
    ):
        assert "Carrier CR1 now takes 3.0 days" in desk.get_logistics_alerts_impl(who, "2026-03-01")
    for department in ("Purchasing", "Production"):
        assert desk.get_logistics_alerts_impl(
            RadarContext("x", "X", "analyst", department), "2026-03-01"
        ).startswith("ERROR: this tool is for the Logistics department")
    assert desk.get_logistics_alerts_impl(
        RadarContext("lena", "Lena Roth", "analyst", "Logistics"), "not a date"
    ).startswith("ERROR")
    from radar.departments import allowed_tools

    assert (
        "get_logistics_alerts" in allowed_tools("Logistics")
        and "get_logistics_alerts" in allowed_tools("All")
        and "get_logistics_alerts" not in allowed_tools("Production")
    )
