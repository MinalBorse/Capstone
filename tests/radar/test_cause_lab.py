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
