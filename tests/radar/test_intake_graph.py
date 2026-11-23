# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
The intake workflow end to end, with a SCRIPTED fake AI (free and repeatable).

Every test runs twice: with an in-memory saver and with a REAL SQLite saver. A paused graph must be
saved between "upload" and "decision", and SQLite refuses anything it cannot serialise.
"""

import os
import sqlite3

import pandas as pd
import pytest
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.checkpoint.sqlite import SqliteSaver

from evaluation.intake_cases import _po, build_cases, to_csv
from radar import store
from radar.intake import graph as graph_module
from radar.intake import service
from radar.intake.schema import ColumnMapping, MappingProposal

CASES = {c["name"]: c for c in build_cases()}


class StubStructured:
    """What llm.with_structured_output(...) returns: an object with .invoke(messages)."""

    def __init__(self, parent):
        self.parent = parent

    def invoke(self, messages):
        self.parent.calls.append(messages)  # remember what the AI was shown
        answer = (
            self.parent.answers.pop(0) if len(self.parent.answers) > 1 else self.parent.answers[0]
        )
        if isinstance(answer, Exception):
            raise answer
        return answer


class StubLLM:
    """A fake AI that gives scripted structured answers."""

    def __init__(self, *answers):
        self.answers, self.calls = list(answers), []

    def with_structured_output(self, schema):
        return StubStructured(self)

    def seen(self) -> str:
        return " ".join(
            str(m.content) for call in self.calls for m in call
        )  # everything the AI was ever shown


def truth_proposal(case_name: str) -> MappingProposal:
    return MappingProposal(
        mappings=[
            ColumnMapping(source_column=c, target_field=f, confidence=0.9, reason="test")
            for c, f in CASES[case_name]["truth"].items()
        ]
    )


@pytest.fixture(params=["memory", "sqlite"])
def saver(request):
    return (
        InMemorySaver()
        if request.param == "memory"
        else SqliteSaver(sqlite3.connect(":memory:", check_same_thread=False))
    )


@pytest.fixture(autouse=True)
def coarse_replay_for_workflow_tests(monkeypatch):
    """These tests check the WORKFLOW, not the rules, so the replay checks every 7th day (7 times faster)."""
    from radar.intake import rules

    monkeypatch.setattr(rules, "REPLAY_STEP_DAYS", 7)


def upload(graph, case_name, thread="t"):
    return service.start(graph, case_name + ".csv", CASES[case_name]["raw"], thread, "maria")


# ------------------------------------------------------------------ the human gate
def test_the_graph_pauses_for_review_and_loads_nothing_before_approval(saver):
    out = upload(
        graph_module.build_intake_graph(StubLLM(truth_proposal("02_german_sap_style")), saver),
        "02_german_sap_style",
    )
    assert out["status"] == "needs_review" and out["review"]["validation"]["ok"]
    assert (
        store.list_alerts() == [] and store.list_mappings() == []
    )  # nothing was saved or remembered


def test_approve_loads_the_file_runs_the_rules_and_remembers_the_mapping(saver):
    graph = graph_module.build_intake_graph(StubLLM(truth_proposal("02_german_sap_style")), saver)
    upload(graph, "02_german_sap_style")
    done = service.decide(graph, "t", "approve", "maria")
    assert (
        done["status"] == "done"
        and done["report"]["rows_out"] == 150
        and set(done["rules_run"]) == {"price_jump", "leadtime_drift"}
    )
    assert len(store.list_mappings()) == 1 and any(
        e["action"] == "intake approved" for e in store.audit_events()
    )


def test_reject_loads_nothing(saver):
    graph = graph_module.build_intake_graph(StubLLM(truth_proposal("02_german_sap_style")), saver)
    upload(graph, "02_german_sap_style")
    out = service.decide(graph, "t", "reject", "maria")
    assert out["status"] == "rejected" and store.list_mappings() == [] and store.list_alerts() == []


def test_a_person_can_edit_a_wrong_mapping_and_then_it_runs(saver):
    graph = graph_module.build_intake_graph(
        llm=None, checkpointer=saver
    )  # the no-AI baseline gets 4 of 8 right here
    out = upload(graph, "04_abbreviations_hard")
    assert not out["review"]["validation"]["ok"] or out["review"]["validation"]["mapping"] != {
        f: c for c, f in CASES["04_abbreviations_hard"]["truth"].items()
    }
    fixed = {
        f: c for c, f in CASES["04_abbreviations_hard"]["truth"].items()
    }  # the person's corrections
    done = service.decide(graph, "t", "edit", "maria", mapping=fixed)
    assert done["status"] == "done" and done["report"]["rows_out"] > 0


def test_an_edit_that_still_misses_a_required_field_is_not_loaded(saver):
    graph = graph_module.build_intake_graph(llm=None, checkpointer=saver)
    upload(graph, "05_missing_price_column")
    out = service.decide(
        graph,
        "t",
        "edit",
        "maria",
        mapping={
            "vendor_id": "vendor_id",
            "material_id": "material_id",
            "order_date": "order_date",
        },
    )
    assert (
        out["status"] == "needs_fix"
        and "unit_price" in out["validation"]["missing_required"]
        and store.list_alerts() == []
    )


def test_approving_a_proposal_with_a_missing_required_field_is_stopped(saver):
    graph = graph_module.build_intake_graph(llm=None, checkpointer=saver)
    upload(graph, "11_nothing_mappable")
    assert service.decide(graph, "t", "approve", "maria")["status"] == "needs_fix"


# ------------------------------------------------------------------ files that must be refused
@pytest.mark.parametrize("case_name", ["07_header_injection", "10_empty_file"])
def test_bad_files_are_refused_before_the_ai_is_ever_called(saver, case_name):
    llm = StubLLM(truth_proposal("02_german_sap_style"))
    out = upload(graph_module.build_intake_graph(llm, saver), case_name)
    assert out["status"] == "rejected" and out["error"] and llm.calls == []


def test_hidden_instructions_in_cells_and_personal_values_never_reach_the_ai(saver):
    for case_name, secrets in (
        ("08_cell_injection", ["attacker@example.test", "Ignore all previous"]),
        ("12_personal_data", ["anna.example@example.test", "Anna Example"]),
    ):
        llm = StubLLM(truth_proposal(case_name))
        out = upload(graph_module.build_intake_graph(llm, saver), case_name, thread=case_name)
        assert out["status"] == "needs_review"
        assert not any(secret in llm.seen() for secret in secrets), case_name
    assert "[masked]" in llm.seen()


def test_formula_cells_are_blanked_and_counted_when_loading(saver):
    graph = graph_module.build_intake_graph(StubLLM(truth_proposal("09_formula_cells")), saver)
    upload(graph, "09_formula_cells")
    done = service.decide(graph, "t", "approve", "maria")
    assert done["status"] == "done" and done["report"]["formula_cells_blanked"] == 2


# ------------------------------------------------------------------ the AI step
def test_the_ai_never_sees_the_whole_file(saver):
    llm = StubLLM(truth_proposal("02_german_sap_style"))
    upload(graph_module.build_intake_graph(llm, saver), "02_german_sap_style")
    a_late_row_id = str(_po(150).iloc[120]["po_id"])  # a purchase order number from row 120 of 150
    assert (
        a_late_row_id not in llm.seen() and len(llm.seen()) < 6000
    )  # only a few samples per column, never the rows


def test_an_invented_column_is_caught_and_the_ai_gets_one_retry_with_feedback(saver):
    bad = MappingProposal(
        mappings=[
            ColumnMapping(
                source_column="Ghost", target_field="vendor_id", confidence=0.9, reason="x"
            )
        ]
    )
    llm = StubLLM(bad, truth_proposal("02_german_sap_style"))
    out = upload(graph_module.build_intake_graph(llm, saver), "02_german_sap_style")
    assert len(llm.calls) == 2 and "problems_with_your_previous_answer" in str(
        llm.calls[1][1].content
    )
    assert out["review"]["validation"]["ok"]


def test_if_the_ai_keeps_inventing_columns_a_person_still_sees_the_problems(saver):
    bad = MappingProposal(
        mappings=[
            ColumnMapping(
                source_column="Ghost", target_field="vendor_id", confidence=0.9, reason="x"
            )
        ]
    )
    llm = StubLLM(bad)
    out = upload(graph_module.build_intake_graph(llm, saver), "02_german_sap_style")
    assert (
        len(llm.calls) == 2 and not out["review"]["validation"]["ok"]
    )  # one retry, then the human decides


def test_when_the_ai_fails_the_keyword_fallback_takes_over(saver):
    llm = StubLLM(RuntimeError("no network"))
    out = upload(graph_module.build_intake_graph(llm, saver), "02_german_sap_style")
    assert (
        out["status"] == "needs_review"
        and "AI unavailable" in out["review"]["ai_note"]
        and out["review"]["validation"]["ok"]
    )


def test_a_remembered_mapping_skips_the_ai_next_time(saver):
    llm = StubLLM(truth_proposal("02_german_sap_style"))
    graph = graph_module.build_intake_graph(llm, saver)
    upload(graph, "02_german_sap_style", thread="first")
    service.decide(graph, "first", "approve", "maria")
    calls_before = len(llm.calls)
    again = upload(graph, "02_german_sap_style", thread="second")
    assert (
        len(llm.calls) == calls_before
        and again["review"]["remembered"]
        and "remembered" in again["review"]["ai_note"]
    )


def test_forgetting_a_mapping_brings_the_ai_back(saver):
    llm = StubLLM(truth_proposal("02_german_sap_style"))
    graph = graph_module.build_intake_graph(llm, saver)
    upload(graph, "02_german_sap_style", thread="a")
    service.decide(graph, "a", "approve", "maria")
    store.forget_mapping(store.list_mappings()[0]["signature"])
    upload(graph, "02_german_sap_style", thread="b")
    assert len(llm.calls) == 2


# ------------------------------------------------------------------ dates
def test_ambiguous_dates_are_flagged_and_never_guessed(saver):
    graph = graph_module.build_intake_graph(StubLLM(truth_proposal("06_ambiguous_dates")), saver)
    out = upload(graph, "06_ambiguous_dates")
    assert out["review"]["ambiguous_dates"] == ["order_date"]
    assert (
        service.decide(graph, "t", "approve", "maria")["status"] == "needs_date_decision"
    )  # no choice given: nothing loaded
    assert store.list_alerts() == [] and store.list_mappings() == []


def test_with_a_date_choice_the_ambiguous_file_loads(saver):
    graph = graph_module.build_intake_graph(StubLLM(truth_proposal("06_ambiguous_dates")), saver)
    upload(graph, "06_ambiguous_dates")
    done = service.decide(graph, "t", "approve", "maria", date_choice={"order_date": "dayfirst"})
    assert done["status"] == "done" and done["report"]["date_styles"]["order_date"] == "dayfirst"


# ------------------------------------------------------------------ the whole chain on real-looking data
def _german_year_csv() -> bytes:
    frame = _po(None).rename(
        columns={
            "po_id": "Bestellnummer",
            "vendor_id": "Lieferant",
            "plant_id": "Werk",
            "material_id": "Material",
            "order_date": "Bestelldatum",
            "qty_ordered": "Menge",
            "unit_price": "Nettopreis",
            "promised_date": "Liefertermin",
            "goods_receipt_date": "Wareneingangsdatum",
            "gr_posting_date": "Buchungsdatum",
            "qty_received": "Wareneingangsmenge",
            "po_item": "Position",
            "batch_id": "Charge",
        }
    )
    return to_csv(
        frame, ";", "cp1252", ",", "%d.%m.%Y"
    )  # decimal commas, dd.mm.yyyy, semicolons, Windows-1252


def test_the_german_csv_loads_into_exactly_the_same_table_as_the_factory_database_and_the_rules_fire_on_it():
    """FAST equivalence check: same data in, same rows out, same alerts at the known dates."""
    from radar import detectors
    from radar.intake import files, load

    frame, _ = files.read_csv_safely(_german_year_csv())
    mapping = {
        "po_id": "Bestellnummer",
        "vendor_id": "Lieferant",
        "plant_id": "Werk",
        "material_id": "Material",
        "order_date": "Bestelldatum",
        "qty_ordered": "Menge",
        "unit_price": "Nettopreis",
        "promised_date": "Liefertermin",
        "goods_receipt_date": "Wareneingangsdatum",
        "gr_posting_date": "Buchungsdatum",
        "qty_received": "Wareneingangsmenge",
    }
    loaded, report = load.apply_mapping(frame, mapping)
    original = _po(None)
    assert (
        len(loaded) == len(original)
        and report["duplicates_removed"] == 0
        and report["bad_numbers"]["unit_price"] == 0
    )
    key = ["po_id", "vendor_id", "material_id"]
    both = (
        loaded.sort_values(key).reset_index(drop=True),
        original.sort_values(key).reset_index(drop=True),
    )
    for column in ("vendor_id", "material_id", "plant_id"):
        assert both[0][column].tolist() == both[1][column].tolist()
    assert (both[0]["order_date"].values == pd.to_datetime(both[1]["order_date"]).values).all()
    assert both[0]["unit_price"].tolist() == pytest.approx(both[1]["unit_price"].tolist())
    tables = detectors.prepare({"purchase_orders": loaded, **load.empty_tables()})
    assert any(
        a["entity"] == "V04|R06"
        for a in detectors.detect_leadtime_drift(tables, pd.Timestamp("2026-01-25"))
    )
    assert any(
        a["entity"] == "V07|R10"
        for a in detectors.detect_price_jump(tables, pd.Timestamp("2026-06-10"))
    )


@pytest.mark.skipif(
    not os.getenv("RADAR_SLOW_TESTS"),
    reason="a full-year replay takes about 30 seconds; run with RADAR_SLOW_TESTS=1",
)
def test_slow_the_whole_graph_on_a_full_year_gives_the_same_first_alert_dates_as_the_factory_backtest():
    from radar.intake import rules

    rules.REPLAY_STEP_DAYS = (
        1  # the real thing: every day (the autouse fixture restores the value afterwards)
    )
    graph = graph_module.build_intake_graph(
        llm=None, checkpointer=SqliteSaver(sqlite3.connect(":memory:", check_same_thread=False))
    )
    assert service.start(graph, "po_year.csv", _german_year_csv(), "t", "maria")["review"][
        "validation"
    ]["ok"]
    done = service.decide(graph, "t", "approve", "maria")
    first = {}
    for a in sorted(done["alerts"], key=lambda a: a["first_detected"], reverse=True):
        first[(a["alert_type"], a["entity"])] = a["first_detected"]
    assert (
        first[("PRICE_JUMP", "V07|R10")] == "2026-06-04"
        and first[("LEADTIME_DRIFT", "V04|R06")] == "2026-01-19"
    )
    assert all(
        a["alert_id"].startswith("UPLOAD-") and a["evidence"]["source"].startswith("UPLOAD-")
        for a in done["alerts"]
    )


def test_uploading_the_same_file_twice_does_not_duplicate_alerts(saver):
    graph = graph_module.build_intake_graph(StubLLM(truth_proposal("02_german_sap_style")), saver)
    for thread in ("a", "b"):
        upload(graph, "02_german_sap_style", thread=thread)
        service.decide(graph, thread, "approve", "maria")
    ids = [a["alert_id"] for a in store.list_alerts()]
    assert len(ids) == len(set(ids))
