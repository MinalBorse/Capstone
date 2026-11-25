# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""The cause lab's own machinery (no factories are built here): reading seed ranges, the per-factory view, the tables, and the resumable build."""

import json

from evaluation import cause_lab as lab

BEFORE = {
    "seeds": [1, 2], "alerts": 10, "right": 5, "accuracy": 0.5, "sent_to_human": 1, "confident_wrong": 4,
    "per_seed": [{"seed": 1, "alerts": 6, "right": 6}, {"seed": 2, "alerts": 4, "right": 2}],
    "per_cause": {
        "vendor_slowdown": {"total": 6, "right": 2, "confident_wrong": 3, "answers": {"master_data_error": 4}},
        "master_data_error": {"total": 4, "right": 3, "confident_wrong": 1, "answers": {"price_increase": 1}},
        "bad_batch": {"total": 0, "right": 0, "confident_wrong": 0, "answers": {}},
        "price_increase": {"total": 0, "right": 0, "confident_wrong": 0, "answers": {}},
        "demand_surge": {"total": 0, "right": 0, "confident_wrong": 0, "answers": {}},
    },
}  # fmt: skip


def test_seed_ranges_and_lists_are_read():
    assert lab.parse_seeds("1001-1003") == [1001, 1002, 1003]
    assert lab.parse_seeds("7") == [7]
    assert lab.parse_seeds("1,5,2001-2002") == [1, 5, 2001, 2002]


def test_the_per_factory_view_gives_the_share_of_good_factories_and_the_mean():
    share, mean = lab.factory_view(BEFORE)
    assert (
        share == 0.5 and round(mean, 2) == 0.75
    )  # one of two factories is at least 90% right; (1.0 + 0.5) / 2


def test_the_table_and_the_comparison_show_the_numbers_and_skip_causes_without_alerts():
    text = lab.table(BEFORE)
    assert (
        "5 of 10 alerts named right (50%)" in text
        and "vendor_slowdown | 6 | 2 (33%)" in text
        and "bad_batch" not in text
    )
    after = json.loads(json.dumps(BEFORE))
    after["right"], after["accuracy"] = 9, 0.9
    after["per_cause"]["vendor_slowdown"]["right"] = 6
    comparison = lab.compare(BEFORE, after)
    assert (
        "| vendor_slowdown | 6 | 2 of 6 (33%) | 6 of 6 (100%) |" in comparison
        and "5 of 10 (50%)" in comparison
        and "9 of 10 (90%)" in comparison
    )


def test_the_build_is_resumable_and_does_not_rebuild_a_finished_factory(tmp_path, monkeypatch):
    monkeypatch.setattr(lab, "CACHE", tmp_path)
    (tmp_path / "seed7").mkdir()
    (tmp_path / "seed7" / "explained.json").write_text("[]", encoding="utf-8")
    built = []
    monkeypatch.setattr(lab, "build", lambda seed: built.append(seed) or True)
    assert lab.build_many([7], budget_seconds=10) == (
        0,
        0,
    )  # already built: nothing to do, nothing missing
    assert built == []
    assert lab.build_many([7, 8], budget_seconds=10) == (
        1,
        1,
    )  # 8 was "built" by the stand-in, but no file appeared: still reported missing
    assert built == [8]


# ---------------------------------------------------------------------------
# The scoring ambiguity found on 2026-11-25: an alert that TWO incidents explain (a stock alert on a material with a master data error during
# a demand surge) is marked right for one cause only, because the official scorer returns the FIRST matching incident.
# ---------------------------------------------------------------------------
KEY = [
    {"incident_id": "I3", "incident_type": "DEMAND_SURGE", "start_date": "2026-07-12", "window_end": "2026-08-16", "entities": "F01;P1;R01;R03", "expected_alert_type": "STOCK_COVER_BREACH", "effect_entities": "", "effect_alert_type": ""},
    {"incident_id": "I5", "incident_type": "MASTER_DATA_LEADTIME", "start_date": "2026-02-16", "window_end": "2026-05-17", "entities": "P1;R03", "expected_alert_type": "MASTER_DATA_LEADTIME_GAP", "effect_entities": "P1|R03", "effect_alert_type": "STOCK_COVER_BREACH"},
    {"incident_id": "I1", "incident_type": "SUPPLIER_LEADTIME_DRIFT", "start_date": "2026-04-30", "window_end": "2026-07-14", "entities": "V10;R13", "expected_alert_type": "LEADTIME_DRIFT", "effect_entities": "P3|R13", "effect_alert_type": "STOCK_COVER_BREACH"},
]  # fmt: skip


def an_alert(entity, day, alert_type="STOCK_COVER_BREACH"):
    return {"alert_type": alert_type, "entity": entity, "first_detected": day}


def test_an_alert_that_two_incidents_explain_lists_both_and_the_official_scorer_names_only_the_first():
    from radar import simulator
    from radar.alerts import Alert

    both = an_alert("P1|R03", "2026-07-26")  # on the master data material, during the demand surge
    assert lab.explaining_all(both, KEY) == ["DEMAND_SURGE", "MASTER_DATA_LEADTIME"]
    official = simulator.explaining_incident(
        Alert(
            alert_id="a", message="m", department="Logistics", severity="warn", evidence={}, **both
        ),
        KEY,
    )
    assert (
        official["incident_type"] == "DEMAND_SURGE"
    )  # the first match wins: the master data answer would be marked wrong


def test_the_labs_rule_agrees_with_the_official_scorer_on_the_first_match_and_on_no_match():
    from radar import simulator
    from radar.alerts import Alert

    cases = [
        an_alert("P1|R03", "2026-07-26"),
        an_alert("P1|R03", "2026-03-01"),
        an_alert("P3|R13", "2026-06-01"),
        an_alert("P2|R99", "2026-06-01"),
        an_alert("P1|R03", "2026-09-30"),
    ]
    for case in cases:
        official = simulator.explaining_incident(
            Alert(
                alert_id="a",
                message="m",
                department="Logistics",
                severity="warn",
                evidence={},
                **case,
            ),
            KEY,
        )
        mine = lab.explaining_all(case, KEY)
        assert (official["incident_type"] if official else None) == (mine[0] if mine else None), (
            case
        )  # the same first answer: only the extra matches are new


def test_an_alert_explained_by_one_incident_has_one_acceptable_cause_and_an_unexplained_one_has_none():
    assert lab.explaining_all(an_alert("P3|R13", "2026-06-01"), KEY) == ["SUPPLIER_LEADTIME_DRIFT"]
    assert lab.explaining_all(an_alert("P2|R99", "2026-06-01"), KEY) == []


def test_the_table_shows_the_any_explaining_cause_view_when_the_result_has_it():
    result = json_copy(BEFORE)
    result.update({"right_any": 8, "accuracy_any": 0.8, "ambiguous_alerts": 3})
    result["per_cause"]["vendor_slowdown"]["right_any"] = 5
    result["per_cause"]["master_data_error"]["right_any"] = 3
    text = lab.table(result)
    assert (
        "ANY incident that explains the alert has that cause: 8 of 10 (80%); 3 alerts are explained by more than one cause"
        in text
    )
    assert "vendor_slowdown: strict 2 of 6 (33%), any explaining cause 5 of 6 (83%)" in text


def json_copy(value):
    return json.loads(json.dumps(value))
