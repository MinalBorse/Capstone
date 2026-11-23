# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
evaluation/run_intake_eval.py - measure the purchase-order intake on the 12 test files.

RUN IT (from the project root, after datasets/ebike/generate.py):
    uv run python evaluation/run_intake_eval.py                       # no AI, free: the BASELINE
    uv run python evaluation/run_intake_eval.py --ai                  # the real AI, prompt variant D (costs a few cents)
    uv run python evaluation/run_intake_eval.py --ai --variants ABCDE # compare the five prompt variants

WHAT IS MEASURED
    column accuracy   share of the file's columns mapped to the right field (or rightly to "no field")
    file correct      every column right
    behaviour         files that must be refused ARE refused; ambiguous dates ARE flagged; and so on
Writes evaluation/results/intake_<mode>.md. The AI modes need OPENROUTER_API_KEY in .env (as in Sprint 3).
"""

import argparse
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from evaluation.intake_cases import build_cases  # noqa: E402
from radar.intake import files, mapper, validate  # noqa: E402
from radar.intake.graph import build_profile  # noqa: E402
from radar.intake.schema import MappingProposal  # noqa: E402

RESULTS = PROJECT_ROOT / "evaluation" / "results"


def evaluate_case(case: dict, propose) -> dict:
    """Run one case through inspect -> propose -> validate and compare with the truth."""
    result = {"name": case["name"], "expect": case["expect"]}
    try:
        frame, _ = files.read_csv_safely(case["raw"])
    except files.IntakeError:
        result.update(behaviour="refused", ok=case["expect"] == "rejected")
        return result
    findings = files.scan_for_trouble(frame)
    if findings["injection_headers"]:
        result.update(behaviour="refused", ok=case["expect"] == "rejected")
        return result
    profile = build_profile(files.neutralise(frame, findings), findings)
    proposal: MappingProposal = propose(profile)
    columns = list(frame.columns)
    check = validate.validate_mapping(proposal, columns)
    predicted = {m.source_column: m.target_field for m in proposal.mappings}
    truth = case["truth"]
    right = sum(1 for column, field in truth.items() if predicted.get(column) == field)
    result.update(
        columns=len(truth),
        right=right,
        accuracy=right / len(truth) if truth else 1.0,
        all_right=right == len(truth),
        problems=check["problems"],
        formula=len(findings["formula_cells"]),
        cell_injection=len(findings["injection_cells"]),
        personal=findings["personal_columns"],
        behaviour="reviewed",
    )
    expected = case["expect"]
    if expected == "review_with_problem":
        result["ok"] = bool(check["problems"])  # the file must be flagged, not silently accepted
    elif expected == "ambiguous_date":
        from radar.intake import load

        mapped_date = check["mapping"].get("order_date")
        result["ok"] = (
            mapped_date is not None and load.date_style(frame[mapped_date]) == "ambiguous"
        )
    elif expected == "rejected":
        result["ok"] = False  # it should have been refused earlier
    else:
        result["ok"] = result["all_right"]
    return result


def run(mode: str, propose) -> list[dict]:
    return [evaluate_case(case, propose) for case in build_cases()]


def table(results: list[dict]) -> str:
    lines = ["| Case | Expected | Result | Column accuracy | Pass |", "|---|---|---|---|---|"]
    for r in results:
        accuracy = "-" if "accuracy" not in r else f"{r['right']}/{r['columns']}"
        lines.append(
            f"| {r['name']} | {r['expect']} | {r['behaviour']} | {accuracy} | {'PASS' if r['ok'] else 'FAIL'} |"
        )
    return "\n".join(lines)


def summary(results: list[dict]) -> str:
    passed = sum(r["ok"] for r in results)
    cols = [r for r in results if "accuracy" in r and r["columns"]]
    right, total = sum(r["right"] for r in cols), sum(r["columns"] for r in cols)
    return f"{passed} of {len(results)} cases pass; {right} of {total} columns mapped correctly ({right / total:.0%})"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--ai", action="store_true", help="use the real AI (needs a key)")
    parser.add_argument(
        "--variants", default=mapper.DEFAULT_VARIANT, help="prompt variants to compare, e.g. ABCDE"
    )
    args = parser.parse_args()
    RESULTS.mkdir(parents=True, exist_ok=True)
    if not args.ai:
        results = run("baseline", mapper.deterministic_proposal)
        text = f"### Intake evaluation: no-AI baseline (keyword matching only)\n\n{summary(results)}\n\n{table(results)}\n"
        (RESULTS / "intake_baseline.md").write_text(text, encoding="utf-8")
        print(text)
        return
    from app.llm import get_llm

    llm = get_llm()
    sections = ["### Intake evaluation with the real AI\n"]
    for variant in args.variants:
        results = run(variant, lambda profile, v=variant: mapper.propose_mapping(profile, llm, v))
        sections.append(f"#### Prompt variant {variant}: {summary(results)}\n\n{table(results)}\n")
    text = "\n".join(sections)
    (RESULTS / "intake_ai.md").write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
