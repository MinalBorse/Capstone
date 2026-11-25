# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
The three plant rules (DEMONSTRATION data). Expected answers WORKED OUT ON PAPER (as of 2026-03-01; the recent window is 2026-02-02 to 03-01, the baseline the 180 days before it):

    BREAKDOWN_SPIKE  P1-L1: 3 x 5 h = 15 h recently, baseline 12 h -> usual 12 x 28 / 180 = 1.87: alert (warn)       P1-L2: 11 h, below the 12 h line: none
                     P2-L1: 20 h recently but a baseline of 50 h -> usual 7.78, three times is 23.3: none            P2-L2: 30 h, baseline 0: alert (urgent, at least 24 h)
    INSPECTION_OVERDUE  due 7 days ago and open: overdue (exactly the line); due 6 days ago: not; done on the as-of day: closed; done the day after: still open; scheduled after the as-of day: unknown
    NEAR_MISS_SPIKE  4 recent against a baseline of 6 (usual 0.93, counted as 1): alert; 3 recent: none; 5 recent against a baseline of 20 (usual 3.11, three times 9.3): none; 8 recent: alert (urgent)
"""

import pandas as pd

from radar import desk, detectors, plant_alerts
from radar.alerts import Alert
from radar.context import RadarContext

AS_OF = pd.Timestamp("2026-03-01")
D = pd.Timestamp


def downtime(rows):
    return pd.DataFrame(
        rows,
        columns=[
            "downtime_id",
            "plant_id",
            "line_id",
            "downtime_date",
            "hours",
            "kind",
            "scheduled_date",
        ],
    )


def breakdowns(line, plant, dates_hours):
    return [(f"{line}-{d}", plant, line, D(d), float(h), "breakdown", D(d)) for d, h in dates_hours]


def orders(first="2025-07-01"):
    return pd.DataFrame(
        {
            "order_id": ["o1"],
            "line_id": ["P1-L1"],
            "planned_start": [D(first)],
            "actual_start": [D(first)],
        }
    )


def rule_world(first="2025-07-01"):
    rows = (
        breakdowns(
            "P1-L1",
            "P1",
            [
                ("2026-02-05", 5),
                ("2026-02-12", 5),
                ("2026-02-20", 5),
                ("2025-10-10", 6),
                ("2025-12-15", 6),
                ("2026-03-03", 9),
            ],
        )  # the last one is after the as-of day
        + [
            ("PM1", "P1", "P1-L1", D("2026-02-10"), 8.0, "planned maintenance", D("2026-01-13"))
        ]  # planned maintenance is not a breakdown
        + breakdowns("P1-L2", "P1", [("2026-02-05", 6), ("2026-02-12", 5)])
        + breakdowns(
            "P2-L1",
            "P2",
            [("2026-02-05", 10), ("2026-02-12", 10), ("2025-10-10", 25), ("2025-12-15", 25)],
        )
        + breakdowns("P2-L2", "P2", [("2026-02-05", 10), ("2026-02-12", 10), ("2026-02-20", 10)])
    )
    inspections = pd.DataFrame(
        [
            ("I1", "P1", "Paint", D("2026-01-23"), D("2026-02-22"), pd.NaT),
            ("I2", "P1", "Assembly", D("2026-01-24"), D("2026-02-23"), pd.NaT),
            ("I3a", "P2", "Warehouse", D("2025-12-26"), D("2026-01-25"), pd.NaT),
            (
                "I3b",
                "P2",
                "Warehouse",
                D("2026-01-21"),
                D("2026-02-20"),
                pd.NaT,
            ),  # due 9 days ago: overdue too
            ("I4", "P3", "Paint", D("2026-01-11"), D("2026-02-10"), D("2026-03-01")),
            ("I5", "P3", "Assembly", D("2026-01-11"), D("2026-02-10"), D("2026-03-02")),
            ("I6", "P2", "Paint", D("2026-03-02"), D("2026-02-10"), pd.NaT),
        ],
        columns=["inspection_id", "plant_id", "area", "scheduled_date", "due_date", "done_date"],
    )

    def nm(plant, area, dates):
        return [(f"{plant}{area}{d}", plant, area, D(d), "forklift", 2, pd.NaT) for d in dates]

    near = (
        nm(
            "P1",
            "Assembly",
            [
                "2026-02-05",
                "2026-02-10",
                "2026-02-15",
                "2026-02-20",
                "2026-03-03",
                "2025-09-01",
                "2025-10-01",
                "2025-11-01",
                "2025-12-01",
                "2025-12-20",
                "2026-01-15",
            ],
        )
        + nm("P1", "Paint", ["2026-02-05", "2026-02-12", "2026-02-20"])
        + nm(
            "P2",
            "Warehouse",
            ["2026-02-03", "2026-02-08", "2026-02-13", "2026-02-18", "2026-02-23"]
            + [f"2025-{m:02d}-{d:02d}" for m in (9, 10, 11, 12) for d in (3, 8, 13, 18, 23)],
        )
        + nm("P3", "Paint", [f"2026-02-{d:02d}" for d in range(3, 27, 3)])
    )
    return {
        "production_orders": orders(first),
        "machine_downtime": downtime(rows),
        "safety_inspections": inspections,
        "near_misses": pd.DataFrame(
            near,
            columns=[
                "near_miss_id",
                "plant_id",
                "area",
                "event_date",
                "category",
                "severity",
                "closed_date",
            ],
        ),
    }


def test_a_line_that_lost_15_hours_against_a_usual_1_9_raises_the_alert_and_the_near_misses_do_not():
    found = {a["entity"]: a for a in plant_alerts.detect_breakdown_spike(rule_world(), AS_OF)}
    assert (
        set(found) == {"P1-L1", "P2-L2"}
    )  # P1-L2 has 11 h, P2-L1's baseline makes 20 h unremarkable; planned maintenance and the breakdown after the as-of day do not count
    assert found["P1-L1"]["severity"] == "warn" and found["P2-L2"]["severity"] == "urgent"
    assert found["P1-L1"]["evidence"] == {
        "line": "P1-L1",
        "recent_hours": 15.0,
        "usual_hours_per_28_days": 1.87,
    }
    assert found["P1-L1"][
        "message"
    ] == "Line P1-L1 lost 15 hours to breakdowns in the last 28 days; usually 1.9." and found[
        "P2-L2"
    ]["message"].endswith("usually 0.0.")


def test_the_line_is_exactly_twelve_hours():
    world = rule_world()
    world["machine_downtime"] = downtime(
        breakdowns("P1-L2", "P1", [("2026-02-05", 6), ("2026-02-12", 6)])
    )
    assert [a["entity"] for a in plant_alerts.detect_breakdown_spike(world, AS_OF)] == [
        "P1-L2"
    ]  # 12 h is enough


def test_an_inspection_is_overdue_from_exactly_seven_days_and_only_while_it_is_not_done():
    found = {a["entity"]: a for a in plant_alerts.detect_inspection_overdue(rule_world(), AS_OF)}
    assert (
        set(found) == {"P1|Paint", "P2|Warehouse", "P3|Assembly"}
    )  # not P1|Assembly (6 days), not P3|Paint (done on the as-of day), not P2|Paint (not scheduled yet on the as-of day)
    assert (
        found["P1|Paint"]["evidence"]
        == {"plant": "P1", "area": "Paint", "overdue_inspections": 1, "oldest_days": 7}
        and found["P1|Paint"]["severity"] == "warn"
    )
    assert (
        found["P2|Warehouse"]["evidence"]["overdue_inspections"] == 2
        and found["P2|Warehouse"]["evidence"]["oldest_days"] == 35
        and found["P2|Warehouse"]["severity"] == "urgent"
    )
    assert (
        found["P3|Assembly"]["evidence"]["oldest_days"] == 19
    )  # done the day AFTER the as-of day: still open on it
    assert (
        found["P2|Warehouse"]["message"]
        == "2 safety inspections of Warehouse in plant P2 are overdue, the oldest by 35 days."
    )
    assert (
        found["P1|Paint"]["message"]
        == "1 safety inspection of Paint in plant P1 is overdue, the oldest by 7 days."
    )


def test_a_near_miss_cluster_needs_four_in_28_days_and_three_times_the_usual_counted_as_at_least_one():
    found = {a["entity"]: a for a in plant_alerts.detect_near_miss_spike(rule_world(), AS_OF)}
    assert (
        set(found) == {"P1|Assembly", "P3|Paint"}
    )  # P1|Paint has 3, P2|Warehouse has 5 against a usual 3.1; the near-miss of 2026-03-03 is not known yet
    assert (
        found["P1|Assembly"]["evidence"]
        == {"plant": "P1", "area": "Assembly", "recent": 4, "usual_per_28_days": 0.93}
        and found["P1|Assembly"]["severity"] == "warn"
    )
    assert (
        found["P3|Paint"]["severity"] == "urgent" and found["P3|Paint"]["evidence"]["recent"] == 8
    )
    assert (
        found["P1|Assembly"]["message"]
        == "Assembly in plant P1 had 4 near-misses in the last 28 days; usually 0.9."
    )


def test_the_spike_rules_say_nothing_until_208_days_of_data_exist_but_the_inspection_rule_does():
    young = rule_world(first="2025-10-01")  # 151 days of history on the as-of day
    assert (
        plant_alerts.detect_breakdown_spike(young, AS_OF) == []
        and plant_alerts.detect_near_miss_spike(young, AS_OF) == []
    )
    assert len(plant_alerts.detect_inspection_overdue(young, AS_OF)) == 3
    just = rule_world(first=f"{(AS_OF - pd.Timedelta(days=208)):%Y-%m-%d}")  # exactly 208 days
    assert plant_alerts.detect_breakdown_spike(just, AS_OF) != []


def test_a_dataset_without_the_tables_is_not_an_error_the_rules_stay_silent_and_the_text_says_why():
    t = {"production_orders": orders()}
    assert (
        plant_alerts.has_plant_data(t) is False and plant_alerts.run_plant_detectors(t, AS_OF) == []
    )
    text = plant_alerts.alerts_as_text([], AS_OF, t)
    assert (
        "no maintenance and safety data" in text
        and "regenerate the practice data" in text
        and "datasets/" not in text
        and "DEMONSTRATION DATA" in text
    )


def test_the_three_rules_run_together_in_a_fixed_order_and_the_alert_model_accepts_their_types():
    alerts = plant_alerts.run_plant_detectors(rule_world(), AS_OF)
    assert [a["alert_type"] for a in alerts] == ["BREAKDOWN_SPIKE"] * 2 + [
        "INSPECTION_OVERDUE"
    ] * 3 + ["NEAR_MISS_SPIKE"] * 2
    for a in alerts:
        Alert(
            alert_id=f"{a['alert_type']}:{a['entity']}:2026-03-01",
            alert_type=a["alert_type"],
            entity=a["entity"],
            department=a["department"],
            severity=a["severity"],
            first_detected=a["as_of"],
            message=a["message"],
            evidence=a["evidence"],
        )
    assert all(detectors.DEPARTMENT_OF[t] == "Production" for t in plant_alerts.NEW_TYPES) and {
        a["department"] for a in alerts
    } == {"Production"}


def test_the_text_and_the_table_for_people_always_say_demonstration_data():
    t = rule_world()
    alerts = plant_alerts.run_plant_detectors(t, AS_OF)
    text = plant_alerts.alerts_as_text(alerts, AS_OF, t)
    assert (
        text.startswith("On 2026-03-01, 7 plant rules fire:")
        and "- Breakdown Spike (warn): Line P1-L1 lost 15 hours" in text
        and "DEMONSTRATION DATA: invented, not connected to production." in text
    )
    assert plant_alerts.alerts_as_text([], AS_OF, t).startswith(
        "On 2026-03-01 none of the three plant rules fires"
    ) and "DEMONSTRATION DATA" in plant_alerts.alerts_as_text([], AS_OF, t)
    assert list(plant_alerts.alerts_frame(alerts).columns) == ["Rule", "About", "Severity", "What"]


def test_nothing_after_the_as_of_day_changes_a_rule():
    """No peeking: a breakdown, a near-miss and a completed inspection of later days are all in the world and none of them counts."""
    base = plant_alerts.run_plant_detectors(rule_world(), AS_OF)
    later = rule_world()
    later["machine_downtime"] = pd.concat(
        [
            later["machine_downtime"],
            downtime(breakdowns("P1-L2", "P1", [("2026-03-02", 9), ("2026-03-04", 9)])),
        ],
        ignore_index=True,
    )
    assert plant_alerts.run_plant_detectors(later, AS_OF) == base


def test_the_tools_are_for_production_and_admins_only(monkeypatch):
    monkeypatch.setattr(desk, "_tables", lambda: rule_world())
    for who in (
        RadarContext("paul", "Paul Wolf", "analyst", "Production"),
        RadarContext("root", "Admin", "admin", "All"),
    ):
        assert "Line P1-L1 lost 15 hours" in desk.get_maintenance_view_impl(
            who, "2026-03-01"
        ) and "overdue" in desk.get_safety_view_impl(who, "2026-03-01")
    for department in ("Purchasing", "Logistics"):
        for tool in (desk.get_maintenance_view_impl, desk.get_safety_view_impl):
            assert tool(RadarContext("x", "X", "analyst", department), "2026-03-01").startswith(
                "ERROR: this tool is for the Production department"
            )
    assert desk.get_safety_view_impl(
        RadarContext("paul", "Paul Wolf", "analyst", "Production"), "not a date"
    ).startswith("ERROR")
    from radar.departments import allowed_tools

    assert {"get_maintenance_view", "get_safety_view"} <= allowed_tools("Production") and {
        "get_maintenance_view",
        "get_safety_view",
    } <= allowed_tools("All")
    assert not {"get_maintenance_view", "get_safety_view"} & (
        allowed_tools("Purchasing") | allowed_tools("Logistics")
    )
