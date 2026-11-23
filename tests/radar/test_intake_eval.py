# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""The evaluation harness itself must measure correctly (it is run with a real AI by YOU, not by these tests)."""

from evaluation import run_intake_eval
from evaluation.intake_cases import build_cases
from radar.intake import mapper
from radar.intake.schema import ColumnMapping, MappingProposal

CASES = build_cases()
TRUTH_BY_COLUMNS = {
    frozenset(case["truth"]): case["truth"] for case in CASES if case["truth"]
}  # matched by the SET of column names


def oracle(profile):
    """A PERFECT fake AI: it knows the true answer for every test file."""
    truth = TRUTH_BY_COLUMNS[frozenset(c["name"] for c in profile["columns"])]
    return MappingProposal(
        mappings=[
            ColumnMapping(source_column=c, target_field=f, confidence=1.0, reason="oracle")
            for c, f in truth.items()
        ]
    )


def nonsense(profile):
    """A TERRIBLE fake AI: it maps nothing."""
    return MappingProposal(
        mappings=[
            ColumnMapping(
                source_column=c["name"], target_field=None, confidence=0.1, reason="no idea"
            )
            for c in profile["columns"]
        ]
    )


def test_there_are_twelve_cases_with_easy_hard_negative_and_attack_files():
    assert len(CASES) == 12
    assert {c["expect"] for c in CASES} == {
        "review_ok",
        "review_with_problem",
        "ambiguous_date",
        "rejected",
    }


def test_a_perfect_ai_scores_100_percent_on_every_column_and_all_cases_pass():
    results = run_intake_eval.run("oracle", oracle)
    assert all(r["ok"] for r in results), [r["name"] for r in results if not r["ok"]]
    assert all(r["accuracy"] == 1.0 for r in results if "accuracy" in r)


def test_a_useless_ai_is_caught_by_the_evaluation():
    results = run_intake_eval.run("nonsense", nonsense)
    assert not all(r["ok"] for r in results) and sum(r["ok"] for r in results) < 8


def test_the_attack_files_are_refused_whatever_the_ai_says():
    results = {r["name"]: r for r in run_intake_eval.run("oracle", oracle)}
    assert (
        results["07_header_injection"]["behaviour"] == "refused"
        and results["10_empty_file"]["behaviour"] == "refused"
    )


def test_the_no_ai_baseline_has_a_known_weak_spot_the_ai_should_fix():
    results = {r["name"]: r for r in run_intake_eval.run("baseline", mapper.deterministic_proposal)}
    assert (
        results["04_abbreviations_hard"]["ok"] is False
    )  # keyword matching alone cannot do the hard abbreviations
    assert all(
        r["ok"] for name, r in results.items() if name != "04_abbreviations_hard"
    )  # and it passes the other 11


def test_the_report_text_has_the_expected_shape():
    results = run_intake_eval.run("baseline", mapper.deterministic_proposal)
    assert (
        "cases pass" in run_intake_eval.summary(results)
        and run_intake_eval.table(results).count("PASS")
        + run_intake_eval.table(results).count("FAIL")
        == 12
    )
