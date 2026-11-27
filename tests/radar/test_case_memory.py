# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
The search by MEANING over past alerts (embeddings and ChromaDB), WITHOUT a real embedding model: a stand-in turns words into numbers by a fixed rule
(tests/conftest.py switches it on for every test and points the vector database at a temporary folder). A real measurement:
    uv run python evaluation/run_similar_alerts.py --real
"""

import pytest

pytest.importorskip("chromadb", reason="uv add chromadb")

from evaluation import run_record  # noqa: E402
from evaluation import run_similar_alerts as rs  # noqa: E402
from evaluation.similar_alert_queries import QUERIES  # noqa: E402
from evaluation.simulation_targets import SIMILAR_ALERTS  # noqa: E402
from radar import case_memory, config, store  # noqa: E402
from radar import tools as radar_tools  # noqa: E402
from radar.alerts import Alert  # noqa: E402
from radar.context import RadarContext  # noqa: E402
from radar.departments import ALL_TOOLS, allowed_tools  # noqa: E402
from radar.team import NEVER_IN_A_SPECIALIST, SPECIALISTS  # noqa: E402

BUYER = RadarContext("maria", "Maria Keller", "steward", "Purchasing")
PLANNER = RadarContext("tom", "Tom Berg", "analyst", "Logistics")


def alert(alert_id, kind, entity, department, day, message, severity="warn") -> dict:
    return {
        "alert_id": alert_id,
        "alert_type": kind,
        "entity": entity,
        "department": department,
        "first_detected": day,
        "message": message,
        "severity": severity,
        "evidence": {},
    }


ALERTS = [
    alert(
        "A1",
        "LEADTIME_DRIFT",
        "V04|R06",
        "Purchasing",
        "2026-01-19",
        "Lead time of R06 from V04 rose by 4.8 days.",
    ),
    alert(
        "A2",
        "LEADTIME_DRIFT",
        "V04|R06",
        "Purchasing",
        "2026-03-20",
        "Lead time of R06 from V04 rose by 7.4 days.",
        "urgent",
    ),
    alert(
        "A3",
        "MASTER_DATA_LEADTIME_GAP",
        "P1|R04",
        "Purchasing",
        "2026-02-26",
        "Planned lead time of R04 at P1 was set to 3 days, but it really takes about 14 days.",
    ),
    alert(
        "A4",
        "STOCK_COVER_BREACH",
        "P3|R15",
        "Logistics",
        "2026-04-13",
        "Stock of R15 at P3 is 9% of the safety stock.",
    ),
    alert(
        "A5",
        "SCRAP_SPIKE",
        "F03",
        "Production",
        "2026-02-24",
        "Scrap of F03 is 5.2%, normal is 2.0%.",
    ),
]


# ---------------------------------------------------------------- no test loads a real model
def test_every_test_uses_the_stand_in_and_a_temporary_vector_database(tmp_path):
    assert (
        config.EMBEDDINGS == "stand-in" and case_memory.get_embedder() is case_memory.stand_in_embed
    )
    assert str(config.CASES_PATH).startswith(str(tmp_path))  # never the app's own folder


# ---------------------------------------------------------------- the text and the stand-in
def test_an_alert_becomes_a_short_text_with_its_kind_in_plain_words_and_its_cause():
    text = case_memory.case_text(ALERTS[1], "The vendor is delivering more slowly")
    assert "A vendor is delivering more slowly than before" in text and "rose by 7.4 days" in text
    assert (
        "Department: Purchasing" in text
        and "2026-03-20" in text
        and "Likely cause: The vendor is delivering more slowly." in text
    )
    assert "Likely cause" not in case_memory.case_text(ALERTS[1])  # no cause is invented


def test_the_stand_in_is_a_fixed_rule_that_knows_words_and_not_meanings():
    first, again, other = case_memory.stand_in_embed(
        ["stock is low", "stock is low", "a vendor is late"]
    )
    assert first == again and first != other and abs(sum(v * v for v in first) - 1.0) < 1e-9
    close = sum(
        a * b
        for a, b in zip(
            *case_memory.stand_in_embed(["the stock is low", "stock is very low"]), strict=True
        )
    )
    far = sum(
        a * b
        for a, b in zip(
            *case_memory.stand_in_embed(["the stock is low", "hardly anything left on the shelf"]),
            strict=True,
        )
    )
    assert (
        close > far
    )  # the same words lie close; the same MEANING in other words does not: that is why it measures nothing


# ---------------------------------------------------------------- the vector database
def test_a_search_gives_the_closest_past_alerts_of_the_persons_own_department_only():
    assert case_memory.rebuild(ALERTS) == 5 and case_memory.count() == 5
    assert case_memory.rebuild(ALERTS) == 5  # storing the same alerts again adds nothing
    mine = case_memory.search("lead time of R06 from V04", "Purchasing", k=5)
    assert (
        mine
        and {hit["department"] for hit in mine} == {"Purchasing"}
        and mine[0]["alert_type"] == "LEADTIME_DRIFT"
    )
    assert [hit["similarity"] for hit in mine] == sorted(
        (hit["similarity"] for hit in mine), reverse=True
    )
    assert all(
        hit["department"] == "Logistics"
        for hit in case_memory.search("lead time of R06 from V04", "Logistics", k=5)
    )  # a planner asking a buyer's question gets no buyer's alert
    assert len(case_memory.search("stock", "All", k=5)) == 5  # an admin sees every department


def test_seen_before_keeps_only_earlier_alerts_and_leaves_out_the_one_being_looked_at():
    case_memory.rebuild(ALERTS)
    earlier = case_memory.search(
        case_memory.case_text(ALERTS[1]), "Purchasing", k=3, before="2026-03-20", exclude_id="A2"
    )
    assert (
        earlier
        and "A2" not in [hit["alert_id"] for hit in earlier]
        and all(hit["first_detected"] < "2026-03-20" for hit in earlier)
    )
    assert earlier[0]["alert_id"] == "A1"  # the same vendor and material, two months before
    assert (
        case_memory.search("anything", "Purchasing", before="2026-01-01") == []
        and case_memory.search("  ", "Purchasing") == []
    )


def test_the_keyword_search_it_is_compared_with_also_stays_inside_the_department():
    hits = case_memory.keyword_search("safety stock of R15", ALERTS, "Logistics", k=3)
    assert (
        hits[0]["alert_id"] == "A4"
        and hits[0]["shared_words"] >= 3
        and all(h["department"] == "Logistics" for h in hits)
    )


# ---------------------------------------------------------------- the assistant's tool
def test_the_assistant_has_the_search_as_a_read_only_tool_for_every_department():
    assert "find_similar_alerts" in ALL_TOOLS and all(
        "find_similar_alerts" in allowed_tools(d) for d in ("Purchasing", "Logistics", "Production")
    )
    assert (
        "find_similar_alerts" in SPECIALISTS["alerts"]["tools"]
        and "find_similar_alerts" not in NEVER_IN_A_SPECIALIST
    )  # it only reads


def test_the_tool_answers_from_the_stored_alerts_of_the_persons_department_and_never_from_another():
    store.save_alerts([Alert(**{k: v for k, v in a.items()}) for a in ALERTS])
    text = radar_tools.find_similar_alerts_impl(BUYER, "lead time of R06 from V04 rose")
    assert (
        "found by meaning" in text
        and "Lead time of R06 from V04" in text
        and "proves nothing about a cause" in text
    )
    assert (
        "Stock of R15" not in text and "Scrap of F03" not in text
    )  # a buyer never gets a logistics or production alert
    planner = radar_tools.find_similar_alerts_impl(PLANNER, "lead time of R06 from V04 rose")
    assert "Lead time of R06" not in planner
    assert (
        case_memory.count() == 5
    )  # the alerts were put into the vector database by the first search


def test_with_no_alert_stored_the_tool_says_so():
    assert (
        radar_tools.find_similar_alerts_impl(BUYER, "anything")
        == "No past alert of your department means the same as this."
    )


def test_the_alerts_page_offers_seen_before_and_says_what_the_search_can_and_cannot_show():
    from pathlib import Path

    page = (Path(__file__).resolve().parents[2] / "views" / "radar_alerts.py").read_text(
        encoding="utf-8"
    )
    assert (
        "Seen before? Find similar past alerts" in page
        and "exclude_id=alert[" in page
        and "before=str(alert[" in page
    )
    assert (
        "it proves nothing about a cause" in page and "uv add" not in page
    )  # a page never shows a developer command to a person


# ---------------------------------------------------------------- the evaluation
def test_the_questions_were_written_in_other_words_than_the_alerts_and_cover_the_four_kinds():
    assert len(QUERIES) == 12 and {kind for _, kind in QUERIES} == {
        "LEADTIME_DRIFT",
        "MASTER_DATA_LEADTIME_GAP",
        "STOCK_COVER_BREACH",
        "SCRAP_SPIKE",
    }
    for question, _ in QUERIES:
        assert not any(
            phrase in question.lower() for phrase in ("lead time", "safety stock", "scrap")
        ), question  # those are the words of the alert texts


def test_the_evaluation_asks_both_ways_finds_no_leak_and_finds_the_repeat(tmp_path):
    result = rs.evaluate(ALERTS, case_memory.stand_in_embed, tmp_path / "cases")
    assert (
        len(result["questions"]) == 12
        and result["leaks"] == []
        and result["repeats"] == [{"alert": "A2", "found": True}]
    )
    summary = rs.summarise(result)
    assert (
        summary["alerts"] == 5
        and summary["department_leaks"] == 0
        and summary["repeats_found"] == 1.0
    )
    assert (
        abs(
            summary["gain_over_keywords"]
            - (summary["first_result_right"] - summary["keyword_right"])
        )
        < 1e-9
    )


def test_the_marks_fail_embeddings_that_do_not_beat_the_keyword_search_and_any_leak():
    good = {
        "alerts": 10,
        "questions": 12,
        "first_result_right": 0.92,
        "keyword_right": 0.58,
        "gain_over_keywords": 0.34,
        "department_leaks": 0,
        "repeats": 4,
        "repeats_found": 1.0,
    }
    assert all(ok for _, ok, _ in rs.check_marks(good))
    no_better = {
        **good,
        "first_result_right": 0.83,
        "keyword_right": 0.75,
        "gain_over_keywords": 0.08,
    }
    assert [name for name, ok, _ in rs.check_marks(no_better) if not ok] == [
        "the embeddings beat the keyword search clearly"
    ]  # right often enough, but not worth a vector database
    assert [name for name, ok, _ in rs.check_marks({**good, "department_leaks": 1}) if not ok] == [
        "no result from another department"
    ]
    assert not rs.check_marks({**good, "repeats": 0, "repeats_found": None})[3][
        1
    ]  # not measured is not passed
    assert (
        SIMILAR_ALERTS["min_gain_over_keywords"] >= 0.2
        and SIMILAR_ALERTS["max_department_leaks"] == 0
    )


def test_the_scripted_report_says_it_measures_nothing_and_only_a_real_run_replaces_the_official_one(
    tmp_path, monkeypatch
):
    result = rs.evaluate(ALERTS, case_memory.stand_in_embed, tmp_path / "cases")
    text = rs.report(result, scripted=True)
    assert (
        "measures NOTHING" in text and "has not been measured" in text and "Pass mark" not in text
    )
    real = rs.report(result, scripted=False)
    assert "Pass mark (written first)" in real and "a plain filter is enough" in real
    monkeypatch.setattr(run_record, "RESULTS", tmp_path)
    monkeypatch.setattr(run_record, "commit", lambda: "abc1234")
    (tmp_path / "similar_alerts.md").write_text("OLD", encoding="utf-8")
    _, note = rs.finish(result, scripted=True)
    assert (tmp_path / "similar_alerts.md").read_text(
        encoding="utf-8"
    ) == "OLD" and "did NOT replace" in note
    _, note = rs.finish(result, scripted=False)
    assert (tmp_path / "similar_alerts.md").read_text(
        encoding="utf-8"
    ) != "OLD" and "REPLACED" in note


def test_the_run_needs_exactly_one_mode(monkeypatch):
    for argv in (["x"], ["x", "--fake", "--real"]):
        monkeypatch.setattr("sys.argv", argv)
        with pytest.raises(SystemExit):
            rs.main()
