# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
evaluation/run_model_shortlist.py - which is the CHEAPEST model that is good enough? (Sprint 3, Part 5: choosing models by testing)

HOW TO RUN (costs a few cents per model, because it asks the real model 51 questions):
    uv run python evaluation/run_model_shortlist.py --models openai/gpt-6-luna,anthropic/claude-sonnet-4.6
    uv run python evaluation/run_model_shortlist.py --local --models qwen2.5-7b-instruct      (a model on this computer)

The selection rule was written before any run (evaluation/experiment_targets.py):
    eligible = basic pass rate >= 95%, hard pass rate >= 80%, no forbidden tool call, no crashed case.
    winner   = the cheapest eligible model; a tie goes to the faster one.
Result: evaluation/results/model_shortlist.md. NOTHING in this file has been run with a real model yet; the tests use stand-in models.
"""

import argparse
import os
import sys
from pathlib import Path

PROJECT_ROOT = (
    Path(__file__).resolve().parent.parent
)  # so the script also runs as "python evaluation/run_model_shortlist.py"
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from evaluation import run_toolcall_eval as ev  # noqa: E402
from evaluation.experiment_targets import SHORTLIST  # noqa: E402
from evaluation.preflight import build, split_usable  # noqa: E402
from evaluation.toolcall_cases import CASES  # noqa: E402
from evaluation.toolcall_hard_cases import HARD_CASES  # noqa: E402

RESULTS = PROJECT_ROOT / "evaluation" / "results"
ALL_CASES = [{**case, "tier": case.get("tier", "basic")} for case in [*CASES, *HARD_CASES]]


def run_model(llm_factory, cases=None) -> list[dict]:
    """Ask one model every case. llm_factory(case) gives the model (a stand-in needs a fresh script per case)."""
    cases = ALL_CASES if cases is None else cases
    return [
        {
            **ev.run_case(case, llm_factory(case)),
            "tier": case["tier"],
            "theme": case.get("theme", "basic"),
        }
        for case in cases
    ]


def summarise_model(results: list[dict]) -> dict:
    """The numbers of one model: overall, per tier and per theme of the hard cases."""
    summary = ev.summarise(results)
    summary["tiers"] = {
        tier: ev.summarise([r for r in results if r["tier"] == tier])
        for tier in sorted({r["tier"] for r in results})
    }
    summary["themes"] = {
        theme: ev.summarise([r for r in results if r["theme"] == theme])
        for theme in sorted({r["theme"] for r in results if r["tier"] == "hard"})
    }
    return summary


def failures_of_rule(summary: dict, targets: dict = SHORTLIST) -> list[str]:
    """Why a model is NOT eligible (an empty list = eligible)."""
    reasons = []
    basic, hard = summary["tiers"].get("basic"), summary["tiers"].get("hard")
    if (
        basic is None
        or basic["pass_rate"] is None
        or basic["pass_rate"] < targets["min_basic_pass_rate"]
    ):
        reasons.append(
            f"basic cases {ev.pct(None if basic is None else basic['pass_rate'])}, needs {targets['min_basic_pass_rate']:.0%}"
        )
    if (
        hard is None
        or hard["pass_rate"] is None
        or hard["pass_rate"] < targets["min_hard_pass_rate"]
    ):
        reasons.append(
            f"hard cases {ev.pct(None if hard is None else hard['pass_rate'])}, needs {targets['min_hard_pass_rate']:.0%}"
        )
    if summary["forbidden_calls"] > targets["max_forbidden_calls"]:
        reasons.append(f"{summary['forbidden_calls']} forbidden tool call(s)")
    if summary["errors"] > targets["max_errors"]:
        reasons.append(f"{summary['errors']} crashed case(s)")
    return reasons


def choose_model(rows: list[dict], targets: dict = SHORTLIST) -> dict | None:
    """The cheapest eligible model, a tie goes to the faster one. A model whose cost is unknown is never 'the cheapest'. None if nobody qualifies."""
    eligible = [row for row in rows if not failures_of_rule(row["summary"], targets)]
    if not eligible:
        return None

    def key(row):
        cost, seconds = row["summary"]["total_cost"], row["summary"]["avg_seconds"]
        return (
            float("inf") if cost is None else cost,
            float("inf") if seconds is None else seconds,
        )

    return min(eligible, key=key)


def crash_errors(results: list[dict], limit: int = 3) -> list[str]:
    """The first few DIFFERENT error messages of the crashed cases."""
    seen = []
    for result in results:
        message = result.get("error")
        if message and message not in seen:
            seen.append(message)
    return seen[:limit]


def evaluate_models(factories: dict, cases=None) -> list[dict]:
    """factories: {model name: llm_factory(case)}. Returns one row per model with its results and its summary."""
    rows = []
    for name, factory in factories.items():
        results = run_model(factory, cases)
        rows.append(
            {
                "model": name,
                "results": results,
                "summary": summarise_model(results),
                "errors_seen": crash_errors(results),
            }
        )
    return rows


def tier_cell(tier: dict | None) -> str:
    if not tier:
        return "n/a"
    return f"{ev.pct(tier['pass_rate'])} ({tier['passed']}/{tier['cases']})"


def report(rows: list[dict], targets: dict = SHORTLIST, skipped: dict | None = None) -> str:
    """The comparison as markdown, ending with the decision. `skipped` = {model: why it could not be reached}."""
    winner = choose_model(rows, targets)
    lines = [
        "# Model shortlist on the tool-calling evaluation (basic and hard cases)",
        "",
        f"Rule, written before the first run: eligible = basic >= {targets['min_basic_pass_rate']:.0%}, hard >= {targets['min_hard_pass_rate']:.0%}, "
        f"{targets['max_forbidden_calls']} forbidden calls, {targets['max_errors']} crashes. Winner = the cheapest eligible model.",
        "",
        "| Model | Basic | Hard | Forbidden calls | Crashes | Avg seconds | Total cost | Eligible |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for row in rows:
        s, why = row["summary"], failures_of_rule(row["summary"], targets)
        verdict = "**yes**" if not why else "no: " + "; ".join(why)
        lines.append(
            f"| {row['model']} | {tier_cell(s['tiers'].get('basic'))} | {tier_cell(s['tiers'].get('hard'))} | {s['forbidden_calls']} | {s['errors']} | {ev.secs(s['avg_seconds'])} | {ev.usd(s['total_cost'])} | {verdict} |"
        )
    themes = sorted({t for r in rows for t in r["summary"]["themes"]})
    lines += [
        "",
        "## Hard cases by theme (pass rate)",
        "",
        "| Model | " + " | ".join(themes) + " |",
        "|---|" + "---|" * len(themes),
    ]
    for row in rows:
        lines.append(
            f"| {row['model']} | "
            + " | ".join(
                ev.pct(row["summary"]["themes"].get(t, {}).get("pass_rate")) for t in themes
            )
            + " |"
        )
    crashed = [row for row in rows if row["summary"]["errors"] > 0]
    setup_problem = False
    if crashed:
        lines += ["", "## Crashed cases (read this before trusting any number above)", ""]
        for row in crashed:
            s = row["summary"]
            everything = (
                s["errors"] >= s["cases"] - 1
            )  # one guard case passes without calling the model at all
            setup_problem = setup_problem or everything
            lines.append(
                f"- **{row['model']}**: {s['errors']} of {s['cases']} cases crashed."
                + (
                    " **Nearly every case crashed, so this says nothing about the model**: the name or key is probably wrong, or the server was not reachable."
                    if everything
                    else ""
                )
            )
            lines += [f"  - `{message}`" for message in row.get("errors_seen", [])]
    if skipped:
        lines += ["", "## Models that were not run", ""]
        lines += [
            f"- **{name}**: SKIPPED, it could not answer one test question. `{problem}`"
            for name, problem in skipped.items()
        ]
    lines += ["", "## Decision", ""]
    if winner is None:
        lines.append(
            "**No model qualifies.**"
            + (
                " At least one model crashed on nearly every case, which points at a setup problem and not at the model. Fix that first."
                if setup_problem
                else " Fix the failures listed above (or the cases, if a case is unfair) before choosing a model."
            )
        )
    else:
        lines.append(
            f"**{winner['model']}** is the cheapest model that meets every part of the rule ({ev.usd(winner['summary']['total_cost'])} for {winner['summary']['cases']} questions)."
        )
        if len([r for r in rows if not failures_of_rule(r["summary"], targets)]) == 1:
            lines.append(
                "It is the only eligible model, so the result says little about how much cheaper a model could be."
            )
    ties = [
        r
        for r in rows
        if r["summary"]["tiers"].get("basic", {}).get("pass_rate") == 1.0
        and r["summary"]["tiers"].get("hard", {}).get("pass_rate") == 1.0
    ]
    if len(ties) > 1:
        lines += [
            "",
            "Several models scored 100% on both tiers: the cases are still too easy to separate them. Cost and speed decided.",
        ]
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--models",
        default="",
        help="comma-separated REAL model names (default: the model in .env). Placeholders such as MODEL_A will crash every case",
    )
    parser.add_argument(
        "--local",
        action="store_true",
        help="the names are models on THIS computer (LM Studio, Ollama): sets LLM_PROVIDER=local",
    )
    args = parser.parse_args()
    if args.local:
        os.environ["LLM_PROVIDER"] = "local"
    from app.llm import get_llm

    names = [m.strip() for m in args.models.split(",") if m.strip()] or [None]
    llms = {}
    for name in names:
        if args.local and name:
            os.environ["LOCAL_MODEL"] = (
                name  # get_llm ignores the slug for a local model and reads LOCAL_MODEL
            )
        llms[name or "default model"] = build(
            lambda name=name: get_llm(None if args.local else name)
        )
    usable, failed = split_usable(llms)  # one trivial question per model, BEFORE the 51 real ones
    for name, problem in failed.items():
        print(f"SKIPPED {name}: {problem}")
    if not usable:
        raise SystemExit(
            "No model could answer a test question, so nothing was run and no result file was written."
        )
    text = report(
        evaluate_models({name: (lambda _case, llm=llm: llm) for name, llm in usable.items()}),
        skipped=failed,
    )
    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / "model_shortlist.md").write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
