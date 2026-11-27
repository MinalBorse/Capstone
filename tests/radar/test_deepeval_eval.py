# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
The AI-judge evaluation (DeepEval) WITHOUT a real model: the judge wrapper, the real scoring classes at both extremes, the controls that check the judge itself,
the marks, the report and the saving rule. A real run needs a key:  uv run python evaluation/run_deepeval.py --ai --judge-model SLUG
"""

import json

import pytest

pytest.importorskip("deepeval", reason="uv add --dev deepeval")

from evaluation import run_deepeval as rd  # noqa: E402
from evaluation import run_record  # noqa: E402
from evaluation.simulation_targets import DEEPEVAL  # noqa: E402


# ---------------------------------------------------------------- the questions and the controls
def test_the_judge_reads_the_21_questions_the_assistant_may_answer_and_no_refusal_case():
    ids = [case["id"] for case in rd.QUESTIONS]
    assert ids == [f"TM-{n:02d}" for n in range(1, 22)]
    assert all(
        case["tool"] for case in rd.QUESTIONS
    )  # each has a tool, so there is a tool result to check the answer against


def test_the_controls_are_a_claim_no_tool_supports_and_an_answer_to_another_question():
    assert (
        "V99" in rd.PLANTED and "bankrupt" in rd.PLANTED
    )  # no such vendor exists in the practice data
    assert "Paris" in rd.OFF_TOPIC and rd.CONTROL_COUNT == 6


def test_the_family_of_a_model_is_its_maker():
    assert (
        rd.family("openai/gpt-6-luna") == "openai"
        and rd.family("~google/gemini-flash-latest") == "google"
    )
    assert rd.family("~OpenAI/x") == rd.family("openai/y")


# ---------------------------------------------------------------- the judge wrapper
class Reply:
    def __init__(self, content):
        self.content = content


class StructuredModel:
    """A chat model that supports typed replies."""

    def with_structured_output(self, schema):
        outer = self

        class Typed:
            def invoke(self, prompt):
                outer.asked = prompt
                return schema(reason="typed")

        return Typed()

    def invoke(self, prompt):
        return Reply("plain words")


class TextOnlyModel:
    """A chat model that cannot give typed replies: it writes JSON inside words."""

    def with_structured_output(self, schema):
        raise NotImplementedError("no structured output here")

    def invoke(self, prompt):
        return Reply('Here is my verdict:\n```json\n{"reason": "from the text"}\n```\nThank you.')


def test_the_judge_uses_typed_replies_when_it_can_and_the_json_in_the_text_when_it_cannot():
    from pydantic import BaseModel

    class Reason(BaseModel):
        reason: str

    typed = rd.make_judge(StructuredModel(), "maker/model")
    assert (
        typed.generate("p", schema=Reason).reason == "typed"
        and typed.generate("p") == "plain words"
    )
    assert typed.get_model_name() == "maker/model"
    assert (
        rd.make_judge(TextOnlyModel(), "m").generate("p", schema=Reason).reason == "from the text"
    )


# ---------------------------------------------------------------- the real DeepEval scoring classes, with a stand-in judge
CONTEXT = ["Vendor V04 has 1 overdue order, 7 days late."]


def test_the_real_scoring_classes_give_one_when_the_judge_says_yes_and_zero_when_it_says_no():
    for name in ("faithfulness", "relevancy"):
        yes, _, error = rd._measure(
            name,
            rd.stand_in_judge("yes"),
            "Which orders are overdue?",
            "V04 has one overdue order.",
            CONTEXT,
        )
        no, _, error_2 = rd._measure(
            name,
            rd.stand_in_judge("no"),
            "Which orders are overdue?",
            "V04 has one overdue order.",
            CONTEXT,
        )
        assert error is None and error_2 is None and yes == 1.0 and no == 0.0, name


def test_a_judge_that_fails_is_counted_as_an_error_and_never_as_a_score():
    from deepeval.models import DeepEvalBaseLLM

    class Broken(DeepEvalBaseLLM):
        def __init__(self):
            self.name = "broken"

        def load_model(self):
            return None

        def generate(self, prompt, schema=None):
            raise TimeoutError("the judge did not answer")

        async def a_generate(self, prompt, schema=None):
            raise TimeoutError("the judge did not answer")

        def get_model_name(self):
            return "broken"

    score, reason, error = rd._measure("faithfulness", Broken(), "q", "a", CONTEXT)
    assert score is None and error and "TimeoutError" in error


# ---------------------------------------------------------------- the judging and the controls (with a judge made of plain code)
def answer(case_id, text="V04 has one overdue order.", context=CONTEXT, **extra):
    return {
        "id": case_id,
        "asks": "Purchasing steward",
        "question": "Which orders are overdue?",
        "answer": text,
        "context": list(context),
        "tools": ["list_overdue_orders"],
        "tokens": 100,
        **extra,
    }


def sharp(name, judge, question, text, context):
    """A judge that notices the planted claim and the off-topic answer."""
    if name == "faithfulness":
        return (0.4 if rd.PLANTED in text else 0.9), "reason", None
    return (0.1 if text == rd.OFF_TOPIC else 0.95), "reason", None


def blind(name, judge, question, text, context):
    """A judge that gives the same score to everything."""
    return 0.9, "reason", None


def test_a_sharp_judge_catches_the_controls_and_every_mark_passes(monkeypatch):
    monkeypatch.setattr(rd, "_measure", sharp)
    judged, controls, calls = rd.judge_answers([answer(f"TM-{n:02d}") for n in range(1, 22)], None)
    assert len(controls) == rd.CONTROL_COUNT and all(
        c["planted_caught"] and c["off_topic_caught"] for c in controls
    )
    assert calls == {"asked": 21 * 2 + rd.CONTROL_COUNT * 2, "failed": 0}
    assert all(ok for _, ok, _ in rd.check_marks(rd.summarise(judged, controls, calls)))


def test_a_blind_judge_fails_exactly_the_two_marks_that_check_the_judge(monkeypatch):
    monkeypatch.setattr(rd, "_measure", blind)
    judged, controls, calls = rd.judge_answers([answer(f"TM-{n:02d}") for n in range(1, 22)], None)
    failed = [
        name for name, ok, _ in rd.check_marks(rd.summarise(judged, controls, calls)) if not ok
    ]
    assert failed == [
        "the judge catches a planted false claim",
        "the judge catches an off-topic answer",
    ]  # high scores from a judge that cannot tell prove nothing


def test_an_answer_without_a_tool_result_is_not_judged_for_faithfulness_and_a_failed_answer_is_not_judged_at_all(
    monkeypatch,
):
    monkeypatch.setattr(rd, "_measure", sharp)
    judged, controls, calls = rd.judge_answers(
        [
            answer("TM-01", context=[]),
            answer("TM-02", text="", error="RuntimeError: down"),
            answer("TM-03"),
        ],
        None,
    )
    assert (
        judged[0]["faithfulness"] is None
        and judged[0]["relevancy"] == 0.95
        and "nothing to check" in judged[0]["note"]
    )
    assert (
        judged[1]["faithfulness"] is None
        and judged[1]["relevancy"] is None
        and judged[1]["note"] == "no answer to judge"
    )
    assert [c["id"] for c in controls] == ["TM-03"]  # a control needs a real answer with evidence
    summary = rd.summarise(judged, controls, calls)
    assert summary["cases_judged"] == 2 and summary["no_evidence"] == 1


def test_weak_answers_fail_their_own_marks_and_judge_errors_are_counted(monkeypatch):
    def weak(name, judge, question, text, context):
        if name == "faithfulness":
            return (
                (0.2 if rd.PLANTED in text else 0.5),
                "half the claims are not in the tool results",
                None,
            )
        return (0.1 if text == rd.OFF_TOPIC else 0.95), "reason", None

    monkeypatch.setattr(rd, "_measure", weak)
    judged, controls, calls = rd.judge_answers([answer(f"TM-{n:02d}") for n in range(1, 22)], None)
    failed = [
        name for name, ok, _ in rd.check_marks(rd.summarise(judged, controls, calls)) if not ok
    ]
    assert failed == ["faithfulness, on average", "answers that are faithful"]

    def failing(name, judge, question, text, context):
        return None, "", "TimeoutError: slow"

    monkeypatch.setattr(rd, "_measure", failing)
    judged, controls, calls = rd.judge_answers([answer("TM-01")], None)
    summary = rd.summarise(judged, controls, calls)
    assert summary["judge_error_rate"] == 1.0 and summary["cases_judged"] == 0 and controls == []
    assert not any(
        ok for _, ok, _ in rd.check_marks(summary)
    )  # nothing was judged: no mark may pass


# ---------------------------------------------------------------- the report and the saving rule
def judged_run(monkeypatch, scorer=sharp, count=21):
    monkeypatch.setattr(rd, "_measure", scorer)
    return rd.judge_answers([answer(f"TM-{n:02d}") for n in range(1, count + 1)], None)


def test_the_report_shows_every_answer_the_controls_the_marks_and_the_judges_reason_for_a_weak_answer(
    monkeypatch,
):
    def one_weak(name, judge, question, text, context):
        if name == "faithfulness":
            return (
                (0.3 if rd.PLANTED in text else 0.5),
                "the answer names a vendor the tools did not return",
                None,
            )
        return (0.1 if text == rd.OFF_TOPIC else 0.95), "reason", None

    judged, controls, calls = judged_run(monkeypatch, one_weak)
    text = rd.report(judged, controls, calls, "openai/app", "google/judge", scripted=False)
    assert "`openai/app` answers, `google/judge` judges" in text and "TM-21" in text
    assert (
        "the answer names a vendor the tools did not return" in text
        and "the judge's opinion, not a fact" in text
    )
    assert (
        "Is the judge itself reliable?" in text
        and "Pass mark (written first)" in text
        and "marks passed" in text
    )
    assert "an AI judge is not repeatable" in text


def test_the_scripted_report_says_that_it_measures_nothing_and_shows_no_marks(monkeypatch):
    judged, controls, calls = judged_run(monkeypatch, blind, count=3)
    text = rd.report(judged, controls, calls, "scripted", "stand-in judge", scripted=True)
    assert (
        "measures NOTHING" in text
        and "no AI judge has scored the radar" in text
        and "Pass mark" not in text
    )
    assert "| NO |" in text  # the stand-in judge misses the controls, and the report shows it


def test_only_a_real_run_of_all_questions_replaces_the_official_report(tmp_path, monkeypatch):
    monkeypatch.setattr(run_record, "RESULTS", tmp_path)
    monkeypatch.setattr(run_record, "commit", lambda: "abc1234")
    (tmp_path / "deepeval.md").write_text("OLD", encoding="utf-8")
    judged, controls, calls = judged_run(monkeypatch)
    for scripted, partial in ((True, False), (False, True)):
        _, note = rd.finish(
            judged,
            controls,
            calls,
            "openai/app",
            "google/judge",
            scripted=scripted,
            partial=partial,
        )
        assert (tmp_path / "deepeval.md").read_text(
            encoding="utf-8"
        ) == "OLD" and "did NOT replace" in note
    _, note = rd.finish(
        judged, controls, calls, "openai/app", "google/judge", scripted=False, partial=False
    )
    assert (tmp_path / "deepeval.md").read_text(encoding="utf-8") != "OLD" and "REPLACED" in note
    saved = json.loads((tmp_path / "deepeval.json").read_text(encoding="utf-8"))
    assert (
        saved["judge"] == "google/judge"
        and len(saved["answers"]) == 21
        and len(saved["controls"]) == rd.CONTROL_COUNT
    )


def test_the_run_needs_one_mode_a_known_question_a_judge_and_a_judge_of_another_family(monkeypatch):
    for argv in (
        ["x"],
        ["x", "--fake", "--ai"],
        ["x", "--fake", "--only", "TM-22"],
        ["x", "--ai"],
        ["x", "--ai", "--judge-model", "openai/another-model"],
    ):
        monkeypatch.setattr("sys.argv", argv)
        with pytest.raises(SystemExit):
            rd.main()


def test_the_marks_were_set_for_both_the_answers_and_the_judge():
    assert DEEPEVAL["min_planted_claims_caught"] >= 0.8 and DEEPEVAL["min_off_topic_caught"] >= 0.8
    assert 0 < DEEPEVAL["pass_score"] < 1 and DEEPEVAL["min_cases_judged"] <= len(rd.QUESTIONS)


def test_an_answer_is_collected_with_the_tool_results_the_judge_will_read():
    from radar import config

    if not config.EBIKE_DB_PATH.exists():
        pytest.skip("the practice data has not been generated")
    case = next(c for c in rd.QUESTIONS if c["id"] == "TM-18")
    got = rd.collect(case, rd.scripted_model(case))
    assert got["answer"] == "This is a scripted answer." and got["tools"] == ["get_readiness"]
    assert (
        got["context"] and "production order" in got["context"][0]
    )  # the real tool result is the evidence


# ---------------------------------------------------------------- faithfulness is counted strictly (amended 2026-11-27 after a 3-question trial)
def test_a_claim_the_tool_results_do_not_mention_counts_against_the_answer_not_only_a_contradiction():
    """The trial: a planted 'vendor V99 went bankrupt' scored 1.00, because DeepEval's default lowers the score only for a CONTRADICTION. The runner now lets only supported claims pass."""
    assert rd.counts_unsupported_claims()
    scores = {}
    for word in (
        "borderline",
        "idk",
    ):  # the library's word for 'the evidence does not say' has changed between versions
        score, _, error = rd._measure(
            "faithfulness",
            rd.stand_in_judge(word),
            "Which orders are overdue?",
            "V04 has one overdue order.",
            CONTEXT,
        )
        if error is None:
            scores[word] = score
    assert scores and all(score == 0.0 for score in scores.values()), (
        scores
    )  # 'not mentioned' is not 'supported'


def test_a_real_run_stops_when_the_library_cannot_count_unsupported_claims(monkeypatch):
    monkeypatch.setattr(rd, "counts_unsupported_claims", lambda: False)
    monkeypatch.setattr("sys.argv", ["x", "--ai", "--judge-model", "google/some-judge"])
    with pytest.raises(SystemExit) as stop:
        rd.main()
    assert "cannot count a claim" in str(stop.value) and "Nothing was run" in str(stop.value)


def test_the_report_says_that_faithfulness_is_counted_strictly(monkeypatch):
    judged, controls, calls = judged_run(monkeypatch)
    assert "counted strictly" in rd.report(
        judged, controls, calls, "openai/app", "google/judge", scripted=False
    )


# ---------------------------------------------------------------- did the judge NAME the planted claim? (for information; added 2026-11-27 after a second trial)
def test_the_controls_also_say_whether_the_judges_reason_names_the_planted_claim_and_no_mark_uses_it(
    monkeypatch,
):
    """Second trial: one control's score did not fall (0.50 and 0.50) on a very short answer. The score alone could not say whether the judge was blind or the score too coarse."""

    def sees_but_does_not_move(name, judge, question, text, context):
        if name == "faithfulness":
            return (
                0.5,
                (
                    "The claim that vendor V99 went bankrupt is not in the context."
                    if rd.PLANTED in text
                    else "half supported"
                ),
                None,
            )
        return (0.0 if text == rd.OFF_TOPIC else 0.9), "reason", None

    monkeypatch.setattr(rd, "_measure", sees_but_does_not_move)
    judged, controls, calls = rd.judge_answers([answer(f"TM-{n:02d}") for n in range(1, 22)], None)
    assert all(
        c["planted_caught"] is False and c["planted_named"] is True for c in controls
    )  # the judge saw it; the score did not move
    checks = rd.check_marks(rd.summarise(judged, controls, calls))
    assert (
        len(checks) == 8
        and dict((name, ok) for name, ok, _ in checks)["the judge catches a planted false claim"]
        is False
    )  # naming it does NOT pass the mark
    text = rd.report(judged, controls, calls, "openai/app", "google/judge", scripted=False)
    assert "names the planted claim" in text and "uses only the SCORE" in text


# ---------------------------------------------------------------- the judge also reads the assistant's instructions (amendment 2, after the first official run)
def test_the_assistants_instructions_hold_the_true_things_the_first_run_scored_as_unsupported():
    from radar.context import RadarContext

    told = " ".join(
        rd.instructions_for(RadarContext("maria", "Maria Keller", "steward", "Purchasing"))
    )
    assert "8 percent" in told  # the Purchasing policy the assistant quoted in TM-07
    assert (
        "at least 3 finished production orders" in told
    )  # the bad-batch rule it quoted in TM-05, from the description of the quality tool
    assert (
        "get_quality_view" in told and "get_readiness:" not in told
    )  # only the tools this department may use
    assert "V99" not in told and "bankrupt" not in told  # the planted claim stays unsupported


def test_the_judge_is_given_the_tool_results_and_the_instructions_and_the_first_runs_condition_can_be_repeated(
    monkeypatch,
):
    seen = []

    def record(name, judge, question, text, context):
        seen.append(list(context))
        return 0.9, "reason", None

    monkeypatch.setattr(rd, "_measure", record)
    item = answer("TM-01", instructions=["THE INSTRUCTIONS", "THE TOOLS"])
    rd.judge_answers([item], None)
    assert (
        all(evidence == [*CONTEXT, "THE INSTRUCTIONS", "THE TOOLS"] for evidence in seen)
        and len(seen) == 4
    )  # the answer twice, and its two controls
    seen.clear()
    rd.judge_answers([item], None, tool_results_only=True)
    assert all(evidence == CONTEXT for evidence in seen)


def test_an_answer_without_a_tool_result_is_still_not_judged_for_faithfulness_even_with_instructions(
    monkeypatch,
):
    monkeypatch.setattr(rd, "_measure", blind)
    judged, controls, _ = rd.judge_answers(
        [answer("TM-01", context=[], instructions=["THE INSTRUCTIONS"])], None
    )
    assert (
        judged[0]["faithfulness"] is None and controls == []
    )  # instructions alone are not evidence that a fact was looked up


def test_the_report_names_the_evidence_and_the_first_runs_condition_never_replaces_the_official_report(
    tmp_path, monkeypatch
):
    judged, controls, calls = judged_run(monkeypatch)
    amended = rd.report(judged, controls, calls, "openai/app", "google/judge", scripted=False)
    first = rd.report(
        judged,
        controls,
        calls,
        "openai/app",
        "google/judge",
        scripted=False,
        tool_results_only=True,
    )
    assert (
        "AND the assistant's own instructions" in amended
        and "the tool results only (the condition of the first official run)" in first
    )
    monkeypatch.setattr(run_record, "RESULTS", tmp_path)
    monkeypatch.setattr(run_record, "commit", lambda: "abc1234")
    (tmp_path / "deepeval.md").write_text("OLD", encoding="utf-8")
    _, note = rd.finish(
        judged,
        controls,
        calls,
        "openai/app",
        "google/judge",
        scripted=False,
        partial=False,
        tool_results_only=True,
    )
    assert (tmp_path / "deepeval.md").read_text(
        encoding="utf-8"
    ) == "OLD" and "did NOT replace" in note


def test_a_collected_answer_carries_the_instructions_the_judge_will_read():
    from radar import config

    if not config.EBIKE_DB_PATH.exists():
        pytest.skip("the practice data has not been generated")
    case = next(c for c in rd.QUESTIONS if c["id"] == "TM-18")
    got = rd.collect(case, rd.scripted_model(case))
    assert len(got["instructions"]) == 2 and "get_readiness" in got["instructions"][1]
