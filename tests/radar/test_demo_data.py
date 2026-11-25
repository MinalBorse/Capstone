# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
The maintenance and safety tables of the generator: INVENTED demonstration data, made from the day number alone with NO random number, so adding them changed no value of any other table (proved by regenerating the dev,
held-out and validation datasets against the batch C generator: every existing table, column and value and every answer key was identical). The tests here pin the new tables and what the three optional incidents do.
"""

import pandas as pd
import pytest

from datasets.ebike import catalog as cat
from datasets.ebike import generate

NEW = ("machine_downtime", "safety_inspections", "near_misses")


@pytest.fixture(scope="module")
def base():
    return generate.simulate("dev", 42)


def plan_with(**incidents):
    return {**cat.INCIDENT_PLANS["dev"], **incidents}


@pytest.mark.parametrize("dataset,seed", [("dev", 42), ("heldout", 7), ("validation", 2026)])
def test_the_new_tables_have_the_same_shape_in_every_dataset_because_they_use_no_random_number(
    dataset, seed
):
    tables, _ = generate.simulate(dataset, seed)
    assert tuple(len(tables[t]) for t in NEW) == (101, 136, 153)


def test_the_tables_have_exactly_these_columns_and_none_points_to_a_person_or_to_free_text(base):
    tables, _ = base
    assert list(tables["machine_downtime"].columns) == [
        "downtime_id",
        "plant_id",
        "line_id",
        "downtime_date",
        "hours",
        "kind",
        "scheduled_date",
    ]
    assert list(tables["safety_inspections"].columns) == [
        "inspection_id",
        "plant_id",
        "area",
        "scheduled_date",
        "due_date",
        "done_date",
    ]
    assert list(tables["near_misses"].columns) == [
        "near_miss_id",
        "plant_id",
        "area",
        "event_date",
        "category",
        "severity",
        "closed_date",
    ]
    from radar import safety

    assert safety.personal_columns(tables) == []
    assert set(tables["near_misses"]["category"]) <= set(generate.NEAR_MISS_CATEGORIES) and set(
        tables["near_misses"]["severity"]
    ) <= {1, 2, 3}
    assert set(tables["near_misses"]["area"]) | set(tables["safety_inspections"]["area"]) == set(
        generate.AREAS
    )


def test_planned_maintenance_is_eight_hours_scheduled_28_days_ahead_and_breakdowns_are_two_to_eight_hours_known_the_same_day(
    base,
):
    d = base[0]["machine_downtime"]
    planned, broke = d[d["kind"] == "planned maintenance"], d[d["kind"] == "breakdown"]
    assert (
        set(planned["hours"]) == {8.0}
        and (
            (
                pd.to_datetime(planned["downtime_date"]) - pd.to_datetime(planned["scheduled_date"])
            ).dt.days
            == 28
        ).all()
    )
    assert (
        broke["hours"].between(2, 8).all()
        and (broke["downtime_date"] == broke["scheduled_date"]).all()
    )
    assert sorted(d["line_id"].unique()) == ["P1-L1", "P1-L2", "P2-L1", "P2-L2", "P3-L1", "P3-L2"]
    assert d["downtime_id"].is_unique and d["downtime_id"].tolist() == sorted(d["downtime_id"])


def test_an_inspection_is_scheduled_30_days_ahead_and_usually_done_within_three_days_and_a_near_miss_closes_within_twelve(
    base,
):
    i, n = base[0]["safety_inspections"], base[0]["near_misses"]
    done = i.dropna(subset=["done_date"])
    assert (
        (pd.to_datetime(i["due_date"]) - pd.to_datetime(i["scheduled_date"])).dt.days == 30
    ).all()
    assert (
        (pd.to_datetime(done["done_date"]) - pd.to_datetime(done["due_date"])).dt.days.between(0, 3)
    ).all()
    closed = n.dropna(subset=["closed_date"])
    assert (
        (
            pd.to_datetime(closed["closed_date"]) - pd.to_datetime(closed["event_date"])
        ).dt.days.between(3, 11)
    ).all()
    last = pd.Timestamp(generate.date(*cat.START_DATE)) + pd.Timedelta(days=cat.TOTAL_DAYS - 1)
    assert (
        i["done_date"].notna().all()
    )  # in the practice plan every inspection is done: none is left over at the end of the data (only incident 11 leaves some undone)
    still_open = n[n["closed_date"].isna()]
    assert (
        len(still_open) > 0
        and (pd.to_datetime(still_open["event_date"]) > last - pd.Timedelta(days=12)).all()
    )  # a near-miss is open only if it happened in the last days of the data


def test_the_tables_are_the_same_every_time_no_random_number():
    a, _ = generate.simulate("dev", 42)
    b, _ = generate.simulate("dev", 42, plan_with())
    for name in NEW:
        assert a[name].equals(b[name]), name


def test_the_three_incidents_do_not_change_any_existing_table(base):
    tables, _ = generate.simulate(
        "dev",
        42,
        plan_with(
            I10={"line": "P2-L1", "from_day": 240, "to_day": 270, "every": 3},
            I11={"plant": "P3", "area": "Paint", "from_day": 120, "to_day": 180},
            I12={"plant": "P1", "area": "Assembly", "from_day": 250, "to_day": 271},
        ),
    )
    for name in base[0]:
        if name not in NEW:
            assert isinstance(base[0][name], pd.DataFrame) and base[0][name].equals(tables[name]), (
                name
            )


def test_incident_10_adds_a_breakdown_every_three_days_on_one_line_inside_its_window_only(base):
    tables, key = generate.simulate(
        "dev", 42, plan_with(I10={"line": "P2-L1", "from_day": 240, "to_day": 270, "every": 3})
    )
    a, b = base[0]["machine_downtime"], tables["machine_downtime"]
    row = next(r for r in key if r["incident_id"] == "I10")
    start, end = pd.Timestamp(row["start_date"]), pd.Timestamp(row["window_end"])
    extra = pd.concat([b, a, a]).drop_duplicates(
        subset=[c for c in b.columns if c != "downtime_id"], keep=False
    )  # the rows that only the incident run has
    assert (
        len(extra) >= 7
        and set(extra["line_id"]) == {"P2-L1"}
        and set(extra["kind"]) == {"breakdown"}
        and extra["hours"].between(6, 9).all()
    )
    assert pd.to_datetime(extra["downtime_date"]).between(start, end).all()
    assert (
        row["incident_type"],
        row["expected_alert_type"],
        row["entities"],
        row["department"],
    ) == ("MACHINE_BREAKDOWNS", "BREAKDOWN_SPIKE", "P2-L1", "Production")


def test_incident_11_leaves_the_inspections_of_one_area_undone_inside_its_window_only(base):
    tables, key = generate.simulate(
        "dev", 42, plan_with(I11={"plant": "P3", "area": "Paint", "from_day": 120, "to_day": 180})
    )
    a, b = base[0]["safety_inspections"], tables["safety_inspections"]
    row = next(r for r in key if r["incident_id"] == "I11")
    start, end = pd.Timestamp(row["start_date"]), pd.Timestamp(row["window_end"])
    in_window = (
        (b["plant_id"] == "P3")
        & (b["area"] == "Paint")
        & pd.to_datetime(b["due_date"]).between(start, end)
    )
    assert (
        in_window.sum() == 2 and b.loc[in_window, "done_date"].isna().all()
    )  # two monthly inspections fall into 60 days
    assert (
        a.loc[~in_window].reset_index(drop=True).equals(b.loc[~in_window].reset_index(drop=True))
    )  # everything else is as before
    assert (row["incident_type"], row["expected_alert_type"], row["entities"]) == (
        "INSPECTION_LAPSE",
        "INSPECTION_OVERDUE",
        "P3|Paint",
    )


def test_incident_12_adds_a_near_miss_every_two_days_in_one_area_inside_its_window_only(base):
    tables, key = generate.simulate(
        "dev",
        42,
        plan_with(I12={"plant": "P1", "area": "Assembly", "from_day": 250, "to_day": 271}),
    )
    a, b = base[0]["near_misses"], tables["near_misses"]
    row = next(r for r in key if r["incident_id"] == "I12")
    start, end = pd.Timestamp(row["start_date"]), pd.Timestamp(row["window_end"])
    extra = pd.concat([b, a, a]).drop_duplicates(
        subset=[c for c in b.columns if c != "near_miss_id"], keep=False
    )
    assert (
        len(extra) == 11
        and set(extra["area"]) == {"Assembly"}
        and set(extra["plant_id"]) == {"P1"}
        and set(extra["category"]) == {"machine guard"}
        and set(extra["severity"]) == {2}
    )
    assert pd.to_datetime(extra["event_date"]).between(start, end).all()
    assert (row["incident_type"], row["expected_alert_type"], row["entities"]) == (
        "NEAR_MISS_CLUSTER",
        "NEAR_MISS_SPIKE",
        "P1|Assembly",
    )
