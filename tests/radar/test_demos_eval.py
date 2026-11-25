# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
The evaluation of the maintenance and safety demonstrations. The scoring definitions are tested with CONTROLLED alerts on the real factory of seed 5001 (planted there: I10 on P2-L1 from 2026-05-25 to 06-24,
I11 on P1|Warehouse from 2026-05-18 to 07-17, I12 on P1|Warehouse from 2026-02-24 to 03-17):
    HIT      the first alert of the right type and entity inside the window
    EXPLAINED  the same type and entity until the end of the window plus 28 days (the rules look back 28 days), for the inspection lapse until the end of the data
    FALSE ALARM  anything else
"""

import pytest

from evaluation import run_demos_eval as ev
from evaluation import run_record
from radar import detectors
from tests.radar.test_maintenance_safety import maintenance_world, safety_world


def fake_rules(monkeypatch, schedule):
    """Make the three rules return the given (type, entity) alerts on the given days and nothing else."""

    def fake(tables, day):
        return [
            detectors.make_alert(kind, entity, "warn", day, "controlled", {})
            for kind, entity in schedule.get(f"{day:%Y-%m-%d}", [])
        ]

    monkeypatch.setattr(ev.plant_alerts, "run_plant_detectors", fake)


def test_the_plan_adds_the_three_incidents_at_valid_places_and_dates_and_keeps_the_practice_incidents():
    plan = ev.demo_plan(5001)
    assert set(ev.random_plan(5001)) <= set(plan) and {"I10", "I11", "I12"} <= set(plan)
    assert (
        ev.demo_plan(5001) == plan and ev.demo_plan(5002) != plan
    )  # the same seed always gives the same factory
    for seed in range(5001, 5021):
        p = ev.demo_plan(seed)
        assert (
            p["I10"]["line"] in ev.LINES
            and p["I10"]["every"] == 3
            and p["I10"]["to_day"] - p["I10"]["from_day"] == 30
            and p["I10"]["from_day"] >= 230
        )
        assert (
            p["I12"]["to_day"] - p["I12"]["from_day"] == 21
            and p["I12"]["from_day"] >= 230
            and p["I12"]["to_day"] <= 430
        )
        assert (
            p["I11"]["to_day"] - p["I11"]["from_day"] == 60
            and p["I11"]["area"] in ev.generate.AREAS
            and p["I11"]["plant"] in ("P1", "P2", "P3")
        )


def test_a_hit_is_the_first_alert_inside_the_window_and_a_lingering_alert_is_explained_not_false(
    monkeypatch,
):
    fake_rules(
        monkeypatch,
        {
            "2026-05-28": [("BREAKDOWN_SPIKE", "P2-L1")],  # a hit, 3 days after the start
            "2026-07-14": [
                ("BREAKDOWN_SPIKE", "P2-L1")
            ],  # 20 days after the window ended: the 28-day look-back still sees it
            "2026-02-28": [("NEAR_MISS_SPIKE", "P1|Warehouse")],  # a hit, 4 days after the start
            "2026-06-19": [
                ("INSPECTION_OVERDUE", "P1|Warehouse")
            ],  # a hit, 32 days after the start
            "2026-09-17": [
                ("INSPECTION_OVERDUE", "P1|Warehouse")
            ],  # the missed inspections are still overdue: explained
        },
    )
    r = ev.replay_factory(5001)
    assert [(i["kind"], i["hit"], i["days"]) for i in r["incidents"]] == [
        ("MACHINE_BREAKDOWNS", True, 3),
        ("INSPECTION_LAPSE", True, 32),
        ("NEAR_MISS_CLUSTER", True, 4),
    ]
    assert r["alerts"] == 5 and r["false_alarms"] == 0


def test_an_alert_too_late_or_for_something_else_is_a_false_alarm(monkeypatch):
    fake_rules(
        monkeypatch,
        {
            "2026-05-28": [("BREAKDOWN_SPIKE", "P2-L1")],
            "2026-04-01": [("BREAKDOWN_SPIKE", "P1-L1")],  # no incident on that line
            "2026-05-01": [
                ("NEAR_MISS_SPIKE", "P1|Warehouse")
            ],  # 45 days after the cluster ended: beyond the 28-day look-back
            "2026-06-19": [("NEAR_MISS_SPIKE", "P3|Paint")],  # right type, wrong entity
        },
    )
    r = ev.replay_factory(5001)
    assert [(i["kind"], i["hit"]) for i in r["incidents"]] == [
        ("MACHINE_BREAKDOWNS", True),
        ("INSPECTION_LAPSE", False),
        ("NEAR_MISS_CLUSTER", False),
    ]
    assert r["alerts"] == 4 and r["false_alarms"] == 3


def test_an_alert_after_the_look_back_and_nothing_inside_the_window_is_a_miss_and_a_false_alarm(
    monkeypatch,
):
    fake_rules(
        monkeypatch, {"2026-08-03": [("BREAKDOWN_SPIKE", "P2-L1")]}
    )  # 40 days after the window ended
    r = ev.replay_factory(5001)
    assert r["incidents"][0]["hit"] is False and r["false_alarms"] == 1


def test_the_real_rules_find_all_three_incidents_of_the_factory_without_a_false_alarm_and_the_summaries_are_exact():
    r = ev.replay_factory(5001)
    assert all(i["hit"] for i in r["incidents"]) and r["false_alarms"] == 0
    assert (r["exact"], r["exact_cases"], r["personal"]) == (6, 6, 0)
    assert (
        r["seconds_max"] < 5.0
    )  # the speed MARK (0.5 s) is judged by the evaluation; under the full suite's load a unit test only guards against a gross slowdown


def test_a_column_that_points_to_a_person_is_counted_as_a_personal_data_hit():
    world = {**maintenance_world(six_lines=True), **safety_world()}
    assert ev.check_summaries(world)[2] == 0
    world["near_misses"]["reporter_name"] = "x"
    assert ev.check_summaries(world)[2] == 1


def test_the_check_summaries_counts_two_cases_per_check_day_and_all_agree_on_the_paper_worlds():
    world = {**maintenance_world(six_lines=True), **safety_world()}
    assert ev.check_summaries(world)[:2] == (
        6,
        6,
    )  # three check days, a downtime case and a safety case each


def good():
    return {
        "recall": 0.9,
        "recall_by_kind": {
            "MACHINE_BREAKDOWNS": [0.9, 10],
            "INSPECTION_LAPSE": [0.9, 10],
            "NEAR_MISS_CLUSTER": [0.9, 10],
        },
        "false_alarms_per_factory": 1.0,
        "median_days_to_detect": 10,
        "seconds_max": 0.1,
        "exact": 6,
        "exact_cases": 6,
        "personal_data_hits": 0,
    }


def test_the_marks_pass_on_a_good_result_and_name_each_one_that_fails():
    assert all(ok for _, ok, _ in ev.check_marks(good()))
    bad = {
        **good(),
        "recall": 0.7,
        "recall_by_kind": {
            "MACHINE_BREAKDOWNS": [0.5, 10],
            "INSPECTION_LAPSE": [0.9, 10],
            "NEAR_MISS_CLUSTER": [0.9, 10],
        },
        "false_alarms_per_factory": 3.0,
        "median_days_to_detect": 30,
        "seconds_max": 0.9,
        "exact": 5,
        "personal_data_hits": 1,
    }
    assert [n for n, ok, _ in ev.check_marks(bad) if not ok] == [
        "recall over all planted incidents",
        "recall of each of the three kinds",
        "false alarms per factory",
        "median days from the start to the first alert",
        "speed: the three rules for one day",
        "the summaries equal the independent computation",
        "no personal data in a safety table or output",
    ]
    assert ev.check_marks({**good(), "median_days_to_detect": None})[3][1] is False


def test_the_report_says_demonstration_data_and_only_a_full_run_replaces_the_official_report(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(run_record, "RESULTS", tmp_path)
    monkeypatch.setattr(run_record, "commit", lambda: "abc1234")
    result = {**good(), "seeds": [1], "incidents": 3, "alerts_per_factory": 2.0}
    text = ev.report({"tuning": result, "confirm": result})
    assert (
        "DEMONSTRATION DATA" in text
        and "7 of 7 marks passed" in text
        and "says nothing about a real plant" in text
    )
    (tmp_path / "demos_eval.md").write_text("OLD", encoding="utf-8")
    _, note = ev.finish({"tuning": result}, full=False)
    assert (tmp_path / "demos_eval.md").read_text(
        encoding="utf-8"
    ) == "OLD" and "did NOT replace" in note
    _, note = ev.finish({"tuning": result, "confirm": result}, full=True)
    assert (tmp_path / "demos_eval.md").read_text(encoding="utf-8") != "OLD" and "REPLACED" in note


def test_the_run_rejects_an_unknown_set(monkeypatch):
    monkeypatch.setattr("sys.argv", ["x", "--sets", "nonsense"])
    with pytest.raises(SystemExit):
        ev.main()
