# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
The downtime view and the safety view (DEMONSTRATION data). Expected answers WORKED OUT ON PAPER (as of 2026-03-01, the period 2026-02-02 to 03-01):

    DOWNTIME  line P1-L1 had orders on 10 different days: 10 x 16 = 160 scheduled hours. It lost 8 h planned maintenance + 5 h + 3 h breakdown = 16 h: 16 / 160 = 10.0%.
              line P1-L2 had orders on 5 days: 80 hours, lost 0. All lines: 16 / 240 = 6.7%. Planned maintenance on 2026-03-05 (scheduled on 2026-02-05, so known) touches the one order planned
              on P1-L1 that day. NOT known on the as-of day and so not counted: a breakdown on 03-03, a maintenance scheduled on 03-02, and a maintenance on 03-20 (beyond the 14 days).
    SAFETY    open and due: S1, S2, S4 (S3 done on 02-20, S4 done on 03-05 = after the as-of day, S5 not due yet, S6 not scheduled yet): 3. Overdue by 7 days or more: S1 (19 days) and S4 (17 days).
              near-misses: 5 in the last 28 days, 3 in the 28 days before, one on 03-03 not known yet, 3 still open.
"""

import pandas as pd

from evaluation import run_demos_eval as ev
from radar import maintenance, safety
from tests.radar.test_plant_alerts import D, downtime

AS_OF = pd.Timestamp("2026-03-01")


def maintenance_world(six_lines=False):
    days = [
        "2026-02-02",
        "2026-02-03",
        "2026-02-04",
        "2026-02-05",
        "2026-02-06",
        "2026-02-09",
        "2026-02-10",
        "2026-02-11",
        "2026-02-12",
        "2026-02-13",
    ]
    rows = [(f"a{d}", "P1-L1", D(d), D(d)) for d in days] + [
        ("old", "P1-L1", D("2026-01-20"), D("2026-01-20")),
        ("O_L1_0305", "P1-L1", D("2026-03-05"), pd.NaT),
        ("O_L1_0306", "P1-L1", D("2026-03-06"), pd.NaT),
    ]
    rows += [(f"b{d}", "P1-L2", D(d), D(d)) for d in days[:5]] + [
        ("O_L2_0305", "P1-L2", D("2026-03-05"), pd.NaT)
    ]
    if six_lines:
        rows += [
            (f"x{line}", line, D("2026-02-02"), D("2026-02-02"))
            for line in ("P2-L1", "P2-L2", "P3-L1", "P3-L2")
        ]
    orders = pd.DataFrame(rows, columns=["order_id", "line_id", "planned_start", "actual_start"])
    dt = downtime(
        [
            ("d1", "P1", "P1-L1", D("2026-02-10"), 8.0, "planned maintenance", D("2026-01-13")),
            ("d2", "P1", "P1-L1", D("2026-02-05"), 5.0, "breakdown", D("2026-02-05")),
            ("d3", "P1", "P1-L1", D("2026-02-12"), 3.0, "breakdown", D("2026-02-12")),
            ("d4", "P1", "P1-L1", D("2026-03-05"), 8.0, "planned maintenance", D("2026-02-05")),
            ("d5", "P1", "P1-L1", D("2026-03-20"), 8.0, "planned maintenance", D("2026-02-20")),
            ("d6", "P1", "P1-L1", D("2026-03-03"), 9.0, "breakdown", D("2026-03-03")),
            ("d7", "P1", "P1-L1", D("2026-03-08"), 8.0, "planned maintenance", D("2026-03-02")),
        ]
    )
    return {"production_orders": orders, "machine_downtime": dt}


def safety_world():
    inspections = pd.DataFrame(
        [
            ("S1", "P1", "Paint", D("2026-01-11"), D("2026-02-10"), pd.NaT),
            ("S2", "P1", "Paint", D("2026-01-27"), D("2026-02-26"), pd.NaT),
            ("S3", "P2", "Assembly", D("2026-01-16"), D("2026-02-15"), D("2026-02-20")),
            ("S4", "P1", "Assembly", D("2026-01-13"), D("2026-02-12"), D("2026-03-05")),
            ("S5", "P3", "Warehouse", D("2026-02-08"), D("2026-03-10"), pd.NaT),
            ("S6", "P2", "Paint", D("2026-03-02"), D("2026-02-10"), pd.NaT),
        ],
        columns=["inspection_id", "plant_id", "area", "scheduled_date", "due_date", "done_date"],
    )
    near = pd.DataFrame(
        [
            ("n1", "P1", "Paint", D("2026-02-05"), "slip or trip", 1, D("2026-02-09")),
            ("n2", "P1", "Paint", D("2026-02-12"), "machine guard", 2, D("2026-03-04")),
            ("n3", "P1", "Paint", D("2026-02-20"), "slip or trip", 3, pd.NaT),
            ("n4", "P2", "Warehouse", D("2026-02-14"), "forklift", 1, D("2026-02-20")),
            ("n5", "P2", "Warehouse", D("2026-02-25"), "chemical", 2, pd.NaT),
            ("n6", "P1", "Assembly", D("2026-01-10"), "forklift", 1, D("2026-01-15")),
            ("n7", "P1", "Assembly", D("2026-01-20"), "forklift", 1, D("2026-01-25")),
            ("n8", "P1", "Assembly", D("2026-01-30"), "forklift", 1, D("2026-02-03")),
            ("n9", "P1", "Paint", D("2026-03-03"), "forklift", 1, pd.NaT),
        ],
        columns=[
            "near_miss_id",
            "plant_id",
            "area",
            "event_date",
            "category",
            "severity",
            "closed_date",
        ],
    )
    return {"safety_inspections": inspections, "near_misses": near}


# ---------------------------------------------------------------- downtime
def test_the_time_lost_is_16_of_160_hours_on_the_first_line_and_6_point_7_percent_overall():
    s = maintenance.downtime_summary(maintenance_world(), AS_OF)
    one, two = s["lines"]
    assert (
        one["line"],
        one["scheduled_hours"],
        one["planned_hours"],
        one["breakdown_hours"],
        one["share_lost"],
    ) == ("P1-L1", 160.0, 8.0, 8.0, 0.1)
    assert (
        two["line"],
        two["scheduled_hours"],
        two["planned_hours"],
        two["breakdown_hours"],
        two["share_lost"],
    ) == ("P1-L2", 80.0, 0.0, 0.0, 0.0)
    assert s["share_lost"] == 0.0667 and s["as_of"] == "2026-03-01"


def test_only_known_planned_maintenance_within_14_days_touches_orders_that_are_not_started():
    one, two = maintenance.downtime_summary(maintenance_world(), AS_OF)["lines"]
    assert one["next_maintenance"] == ["2026-03-05"] and one["orders_touched"] == [
        "O_L1_0305"
    ]  # not 03-08 (scheduled the day after), not 03-20 (beyond 14 days)
    assert (
        two["next_maintenance"] == [] and two["orders_touched"] == []
    )  # its order on 03-05 is not touched: no maintenance on that line


def test_a_started_order_is_not_touched_and_a_day_before_the_window_is_not_counted():
    world = maintenance_world()
    world["production_orders"].loc[
        world["production_orders"]["order_id"] == "O_L1_0305", "actual_start"
    ] = D("2026-02-28")
    assert maintenance.downtime_summary(world, AS_OF)["lines"][0]["orders_touched"] == []
    assert (
        maintenance.downtime_summary(world, AS_OF)["lines"][0]["scheduled_hours"] == 160.0
    )  # the order of 2026-01-20 is outside the 28 days


def test_the_downtime_text_gives_the_numbers_the_exposure_and_the_demonstration_label():
    text = maintenance.downtime_as_text(
        maintenance.downtime_summary(maintenance_world(), AS_OF), AS_OF
    )
    assert (
        text.splitlines()[0]
        == "On 2026-03-01, over the last 28 days the lines lost 6.7% of their scheduled time to downtime (8 hours of breakdown); the worst is line P1-L1 with 10.0%. Planned maintenance in the next 14 days touches 1 production order."
    )
    assert (
        "- Line P1-L1: maintenance on 2026-03-05; 1 order planned on that day will have to move."
        in text
        and "exposure, not delay" in text
        and "DEMONSTRATION DATA" in text
    )
    assert maintenance.downtime_frame(
        maintenance.downtime_summary(maintenance_world(), AS_OF)
    ).iloc[0].to_dict() == {
        "Line": "P1-L1",
        "Scheduled hours": 160.0,
        "Planned maintenance (h)": 8.0,
        "Breakdown (h)": 8.0,
        "Share of time lost": "10.0%",
        "Next maintenance": "2026-03-05",
        "Orders touched": 1,
    }


def test_a_dataset_without_downtime_data_says_so_and_never_names_a_file():
    world = {"production_orders": maintenance_world()["production_orders"]}
    assert maintenance.downtime_summary(world, AS_OF) is None
    text = maintenance.downtime_as_text(None, AS_OF)
    assert (
        "no machine downtime data" in text
        and "regenerate the practice data" in text
        and "datasets/" not in text
        and "DEMONSTRATION DATA" in text
    )
    assert maintenance.downtime_frame(None).empty


# ---------------------------------------------------------------- safety
def test_three_inspections_are_open_and_two_areas_are_overdue_by_a_week_or_more():
    s = safety.safety_summary(safety_world(), AS_OF)
    assert s["inspections_open"] == 3
    assert s["overdue"] == [
        {"plant": "P1", "area": "Assembly", "count": 1, "oldest_days": 17},
        {"plant": "P1", "area": "Paint", "count": 1, "oldest_days": 19},
    ]


def test_the_near_misses_are_counted_by_their_event_date_and_open_until_they_are_closed():
    s = safety.safety_summary(safety_world(), AS_OF)
    assert (s["near_misses_recent"], s["near_misses_previous"], s["near_misses_open"]) == (
        5,
        3,
        3,
    )  # n9 (03-03) is not known; n2 closes on 03-04, after the as-of day: still open
    assert s["busiest_area"] == {"plant": "P1", "area": "Paint", "count": 3} and s[
        "categories"
    ] == {"chemical": 1, "forklift": 1, "machine guard": 1, "slip or trip": 2}


def test_the_safety_text_and_table_are_exact_and_say_demonstration_data_without_personal_data():
    s = safety.safety_summary(safety_world(), AS_OF)
    assert safety.safety_as_text(s, AS_OF).splitlines()[:4] == [
        "On 2026-03-01, 3 safety inspections that were due are not done yet, 2 areas overdue by a week or more.",
        "- Overdue: Assembly in plant P1: 1 inspection, the oldest by 17 days.",
        "- Overdue: Paint in plant P1: 1 inspection, the oldest by 19 days.",
        "In the last 28 days there were 5 near-misses (3 in the 28 days before); 3 are still open. Most were in Paint in plant P1 (3).",
    ]
    assert (
        "DEMONSTRATION DATA: invented, not connected to production, no personal data."
        in safety.safety_as_text(s, AS_OF)
    )
    assert safety.safety_frame(s).to_dict("records")[0] == {
        "Plant": "P1",
        "Area": "Assembly",
        "Overdue inspections": 1,
        "Oldest (days)": 17,
    }


def test_the_safety_text_reads_well_when_nothing_is_open_and_with_a_single_near_miss():
    world = safety_world()
    world["safety_inspections"] = world["safety_inspections"].iloc[0:0]
    world["near_misses"] = world["near_misses"].iloc[[0]]
    text = safety.safety_as_text(safety.safety_summary(world, AS_OF), AS_OF)
    assert text.splitlines()[0] == "On 2026-03-01, every safety inspection that was due is done."
    assert (
        text.splitlines()[1]
        == "In the last 28 days there was 1 near-miss (0 in the 28 days before); 0 are still open."
    )
    assert "Most were in" not in text  # one near-miss is not "the most"


def test_a_column_that_points_to_a_person_or_to_free_text_is_found():
    world = safety_world()
    assert safety.personal_columns(world) == []
    world["near_misses"]["reporter_name"] = "x"
    world["safety_inspections"]["comment"] = "x"
    assert safety.personal_columns(world) == [
        "safety_inspections.comment",
        "near_misses.reporter_name",
    ]


def test_a_dataset_without_safety_data_says_so():
    assert safety.safety_summary({}, AS_OF) is None
    text = safety.safety_as_text(None, AS_OF)
    assert (
        "no safety data" in text
        and "regenerate the practice data" in text
        and "datasets/" not in text
        and safety.safety_frame(None).empty
    )


# ---------------------------------------------------------------- the harness computes the same numbers another way
def test_the_independent_computation_of_the_harness_agrees_with_the_modules_on_the_paper_worlds():
    world = {**maintenance_world(six_lines=True), **safety_world()}
    s = maintenance.downtime_summary(world, AS_OF)
    assert {
        r["line"]: (r["scheduled_hours"], r["planned_hours"], r["breakdown_hours"], r["share_lost"])
        for r in s["lines"]
    } == ev.independent_downtime(world, AS_OF)
    sf = safety.safety_summary(world, AS_OF)
    assert ev.independent_safety(world, AS_OF) == {
        "open_due": 3,
        "overdue": {("P1", "Assembly"): 1, ("P1", "Paint"): 1},
        "recent": 5,
        "previous": 3,
        "still_open": 3,
    }
    assert sf["inspections_open"] == 3 and sf["near_misses_recent"] == 5
