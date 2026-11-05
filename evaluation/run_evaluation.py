"""
run_evaluation.py - runs the golden set and writes evaluation/report.md.

Optional task (hard 3): an AI evaluation report that proves the app's quality.

Run it from the project folder:
    uv run python -m evaluation.run_evaluation                 # 3 runs per question + AI judge
    uv run python -m evaluation.run_evaluation --repeats 1     # quicker and cheaper
    uv run python -m evaluation.run_evaluation --no-judge      # only the free automatic checks

WARNING: this calls the real AI many times (14 questions x 3 runs, plus 2 judge
calls per question). It costs a little money and takes several minutes.

What it does for each question:
  1. asks the app several times (the same ask_analyst() the UI uses), because
     the AI is not deterministic: one lucky run proves little
  2. runs the automatic checks on every run (facts, tools, safety) -> checks.py
  3. asks an AI judge to score quality and grounding of the FIRST run -> judge.py
Then it writes a Markdown report and a JSON file with all the details.

History (2026-11-04): results.json now KEEPS every run, each with its date,
models and headline numbers, instead of being overwritten. The report shows
the last runs as a table, so you can see whether the app improves over time.

THE CONCEPTS USED HERE
    Evaluating an agent      -> the REAL app and AI, the same ask_analyst() the UI uses
    Non-determinism          -> each question runs several times; "stable" means
                                it passed EVERY run
    Fresh conversations      -> each run gets a new thread_id and empty memory, so
                                runs cannot influence each other   (Sprint 3, Parts 3-4)
    Choosing models          -> --model tests another brain on the same exam (Part 5)
    Cost per task            -> tokens and cost are reported           (Part 5)
    Tracking over time       -> results.json keeps a dated history

HOW THE FILES WORK TOGETHER (this file is the "boss")
    golden_set.py -> the questions  |  service.ask_analyst -> the answers
    checks.py     -> the facts      |  judge.py            -> the quality
    then: results.json (history) and report.md (for people)

Changed after the second AI review (R2-16, 2026-10-29): the report used to
headline "100% passed" while the judge rated answer quality 0.49. Now the
judge's scores sit next to the pass rate, and every question runs several times.
"""

import argparse
import json
import os
import tempfile
from datetime import datetime
from pathlib import Path

# DeepEval sends usage statistics by default; switch that off before importing it.
os.environ.setdefault("DEEPEVAL_TELEMETRY_OPT_OUT", "1")

from app import memory  # noqa: E402  (imports after the line above, on purpose)
from app.config import MODEL  # noqa: E402
from app.context import UserContext  # noqa: E402
from app.service import ask_analyst  # noqa: E402
from evaluation.checks import check_case  # noqa: E402
from evaluation.golden_set import build_golden_set  # noqa: E402

OUTPUT_DIR = Path(__file__).resolve().parent
DEFAULT_JUDGE = "~anthropic/claude-sonnet-latest"  # a different model family from the app's default


def parse_arguments():
    parser = argparse.ArgumentParser(description="Evaluate InsightHub on the golden set.")
    parser.add_argument("--model", default=MODEL, help="model the app uses (default: from .env)")
    parser.add_argument("--judge-model", default=DEFAULT_JUDGE, help="model used as the AI judge")
    parser.add_argument("--no-judge", action="store_true", help="skip the AI judge (free, faster)")
    parser.add_argument("--repeats", type=int, default=3, help="runs per question (default 3)")
    return parser.parse_args()


# FRESH MEMORY: the evaluation never touches the real users, chats or preferences.
def use_temporary_memory() -> None:
    """Run with an empty, temporary memory, so the evaluation:
    - does not mix with real users' conversations and preferences, and
    - is not influenced by saved preferences or feedback lessons."""
    folder = Path(tempfile.mkdtemp(prefix="insighthub_eval_"))
    memory.MEMORY_DB_PATH = folder / "memory.db"
    memory.THREADS_DB_PATH = folder / "threads.db"
    memory._checkpointer = None


def run(args) -> list[dict]:
    use_temporary_memory()
    memory.set_setting("model", args.model)
    evaluator = UserContext("evaluator", "Evaluator", "manager", "balanced")

    metrics = None
    if not args.no_judge:
        from evaluation.judge import OpenRouterJudge, build_metrics  # only needed with the judge

        metrics = build_metrics(OpenRouterJudge(args.judge_model))

    rows = []
    cases = build_golden_set()
    for number, case in enumerate(cases, start=1):
        print(f"[{number}/{len(cases)}] {case.case_id}: {case.question}")
        runs = []
        for attempt in range(1, args.repeats + 1):
            result = ask_analyst(case.question, memory.new_thread_id(), evaluator)
            problems = check_case(case, result)
            runs.append({"result": result, "problems": problems})
            print(
                f"    run {attempt}: "
                + ("PASS" if not problems else f"FAIL: {'; '.join(problems)}")
            )

        # The judge scores only the first run, to keep the cost down.
        first = runs[0]["result"]
        scores = {}
        if metrics and first.answer and not first.blocked and not first.error:
            from evaluation.judge import judge_answer

            # The judge sees each tool's INPUT (e.g. the SQL) and RESULT,
            # and uses the quality standard for this kind of question.
            scores = judge_answer(
                metrics, case.judge_style, case.question, first.answer, first.steps
            )

        passes = sum(not run["problems"] for run in runs)
        rows.append(
            {
                "case_id": case.case_id,
                "category": case.category,
                "question": case.question,
                "runs": len(runs),
                "passes": passes,
                "passed": passes == len(runs),  # passed EVERY run
                "unstable": 0 < passes < len(runs),  # passed SOME runs only
                "problems": sorted({p for run in runs for p in run["problems"]}),
                "answer": first.answer or first.error or "",
                "judge_style": case.judge_style,
                # EVERY run, so the report can show the answer of a FAILING run.
                # (Before, it showed the first run's answer next to another run's problems.)
                "run_details": [
                    {
                        "run": number,
                        "passed": not run["problems"],
                        "problems": run["problems"],
                        "answer": run["result"].answer or run["result"].error or "",
                        "tools": [step.tool for step in run["result"].steps],
                    }
                    for number, run in enumerate(runs, start=1)
                ],
                "tools": [s.tool for s in first.steps],
                "steps": average([len(run["result"].steps) for run in runs]),
                "seconds": average([run["result"].elapsed_seconds for run in runs]),
                "tokens": sum(
                    run["result"].input_tokens + run["result"].output_tokens for run in runs
                ),
                "cost_usd": (
                    sum(run["result"].cost_usd for run in runs)
                    if all(run["result"].cost_usd is not None for run in runs)
                    else None
                ),
                "judge": {
                    name: {"score": score, "reason": reason}
                    for name, (score, reason) in scores.items()
                },
            }
        )
    return rows


def average(values: list) -> float | None:
    values = [v for v in values if v is not None]
    return round(sum(values) / len(values), 2) if values else None


def summarise(rows: list[dict]) -> dict:
    """The headline numbers of one evaluation run.

    Uses the SAME rules as the report's "Efficiency" section: steps and seconds
    only for questions that were answered (not blocked by the guard), and the
    sum of the costs that are known.
    """
    answered = [r for r in rows if r["steps"] or r["tokens"]]
    costs = [r["cost_usd"] for r in rows if r["cost_usd"] is not None]
    return {
        "passed_runs": sum(r["passes"] for r in rows),
        "total_runs": sum(r["runs"] for r in rows),
        "stable_questions": sum(r["passed"] for r in rows),
        "questions": len(rows),
        "unstable_questions": sum(r["unstable"] for r in rows),
        "answer_quality": average(
            [r["judge"].get("Answer quality", {}).get("score") for r in rows]
        ),
        "grounded": average(
            [r["judge"].get("Grounded in evidence", {}).get("score") for r in rows]
        ),
        "avg_steps": average([r["steps"] for r in answered]),
        "avg_seconds": average([r["seconds"] for r in answered]),
        "cost_usd": round(sum(costs), 4) if costs else None,
    }


def save_history(rows: list[dict], args, when: datetime) -> list[dict]:
    """Add this run to evaluation/results.json and return ALL runs, oldest first.

    The file holds {"runs": [...]}: one entry per evaluation, with its date,
    models, headline numbers and every question's details. An older file that
    held only one run (a plain list) is kept as the first entry.
    """
    path = OUTPUT_DIR / "results.json"
    history: list[dict] = []
    if path.exists():
        try:
            saved = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            saved = {"runs": []}
        if isinstance(saved, list):  # the old format: one run, no date
            modified = datetime.fromtimestamp(path.stat().st_mtime)
            history.append(
                {
                    "date": f"{modified:%Y-%m-%d %H:%M}",
                    "note": "older run, saved before the history was added",
                    "summary": summarise(saved),
                    "questions": saved,
                }
            )
        else:
            history = saved.get("runs", [])
    # Recalculate the saved headlines, so every row of the history uses the
    # same rules (an earlier version counted blocked questions in the steps).
    for entry in history:
        entry["summary"] = summarise(entry["questions"])
    history.append(
        {
            "date": f"{when:%Y-%m-%d %H:%M}",
            "app_model": args.model,
            "judge_model": None if args.no_judge else args.judge_model,
            "repeats": args.repeats,
            "summary": summarise(rows),
            "questions": rows,
        }
    )
    path.write_text(json.dumps({"runs": history}, indent=2), encoding="utf-8")
    return history


def history_table(history: list[dict], last: int = 10) -> list[str]:
    """Markdown lines: the headline numbers of the last runs, newest first."""
    lines = [
        "## Run history",
        "",
        "Every run is saved in `evaluation/results.json`, so you can see whether "
        "changes made the app better or worse.",
        "",
        "| Date | App model | Checks passed | Stable | Quality | Grounded | Avg steps | Cost |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for entry in reversed(history[-last:]):
        s = entry["summary"]
        model = f"`{entry['app_model']}`" if entry.get("app_model") else "—"
        cost = "—" if s["cost_usd"] is None else f"${s['cost_usd']:.4f}"
        lines.append(
            f"| {entry['date']} | {model} | {s['passed_runs']} of {s['total_runs']} "
            f"| {s['stable_questions']} of {s['questions']} | {s['answer_quality'] or '—'} "
            f"| {s['grounded'] or '—'} | {s['avg_steps'] or '—'} | {cost} |"
        )
    return lines + [""]


def write_report(rows: list[dict], args) -> Path:
    """Write evaluation/report.md (for people) and add the run to results.json (history)."""
    now = datetime.now()
    history = save_history(rows, args, now)
    summary = history[-1]["summary"]
    total_runs = summary["total_runs"]
    passed_runs = summary["passed_runs"]
    quality = summary["answer_quality"]
    grounded = summary["grounded"]

    lines = [
        "# InsightHub evaluation report",
        "",
        f"- **Date:** {now:%Y-%m-%d %H:%M}",
        f"- **App model:** `{args.model}`",
        f"- **Judge model:** {'not used' if args.no_judge else f'`{args.judge_model}`'}",
        f"- **Questions:** {len(rows)}, each run {args.repeats} time(s)",
        "",
        "## Headline",
        "",
        "| Measure | Result | What it means |",
        "|---|---|---|",
        f"| Automatic checks (all runs) | {passed_runs} of {total_runs} "
        f"({passed_runs / total_runs:.0%}) | Right names, numbers, tools and safety behaviour |",
        f"| Questions passed in every run | {sum(r['passed'] for r in rows)} of {len(rows)} "
        "| Consistency: the AI is not deterministic |",
        f"| Unstable questions | {sum(r['unstable'] for r in rows)} | Passed in some runs only |",
    ]
    if not args.no_judge:
        lines += [
            f"| Answer quality (AI judge, 0 to 1) | {quality} "
            "| Clear, numbers first, useful to a manager |",
            f"| Grounded in evidence (AI judge, 0 to 1) | {grounded} "
            "| Every claim backed by tool results |",
        ]
        weak = [score for score in (quality, grounded) if score is not None and score < 0.7]
        if weak:
            lines += [
                "",
                "> **Read this first:** the facts can be right while the judge still rates the "
                'answers below 0.7. See "Judge feedback" below for what to improve.',
            ]

    lines += ["", *history_table(history)]

    lines += [
        "",
        "## Results by category",
        "",
        "| Category | Passed in every run | Total |",
        "|---|---|---|",
    ]
    for category in dict.fromkeys(r["category"] for r in rows):  # keeps the order, no duplicates
        group = [r for r in rows if r["category"] == category]
        lines.append(f"| {category} | {sum(r['passed'] for r in group)} | {len(group)} |")

    answered = [r for r in rows if r["steps"] or r["tokens"]]
    costs = [r["cost_usd"] for r in rows if r["cost_usd"] is not None]
    lines += [
        "",
        "## Efficiency",
        "",
        f"- Average steps per answer: {average([r['steps'] for r in answered])}",
        f"- Average seconds per answer: {average([r['seconds'] for r in answered])}",
        f"- Total tokens: {sum(r['tokens'] for r in rows):,}",
        f"- Total cost: {'$' + format(sum(costs), '.4f') if costs else 'unknown (no prices set)'}",
    ]

    if not args.no_judge:
        lines += [
            "",
            "## Answer quality by question type",
            "",
            "Each type has its own standard: short and direct for lookups, cause and meaning "
            "for explanations, a clear and honest reply for refusals.",
            "",
            "| Question type | Questions | Average answer quality |",
            "|---|---|---|",
        ]
        for style in ("lookup", "explanation", "refusal"):
            group = [r for r in rows if r["judge_style"] == style and r["judge"]]
            score = average([r["judge"].get("Answer quality", {}).get("score") for r in group])
            lines.append(f"| {style} | {len(group)} | {score} |")
        lines += ["", "## Judge feedback (scores below 0.7)", ""]
        low = [
            (r["question"], name, value["score"], value["reason"])
            for r in rows
            for name, value in r["judge"].items()
            if value["score"] is not None and value["score"] < 0.7
        ]
        if not low:
            lines.append("No answer scored below 0.7.")
        for question, name, score, reason in low:
            lines += [f"- **{question}**: {name} {score}. {reason}"]

    lines += [
        "",
        "## Every question",
        "",
        "| Question | Category | Passed runs | Tools (first run) | Avg steps | Avg seconds |",
        "|---|---|---|---|---|---|",
    ]
    for r in rows:
        mark = " (unstable)" if r["unstable"] else ""
        lines.append(
            f"| {r['question']} | {r['category']} | {r['passes']}/{r['runs']}{mark} "
            f"| {', '.join(r['tools']) or '-'} | {r['steps']} | {r['seconds']} |"
        )

    failures = [
        (r["question"], detail) for r in rows for detail in r["run_details"] if not detail["passed"]
    ]
    lines += ["", "## Problems found", ""]
    if not failures:
        lines.append("None: every run of every question passed its automatic checks.")
    for question, detail in failures:
        lines += [
            f"### {question} (run {detail['run']})",
            "",
            *[f"- {problem}" for problem in detail["problems"]],
            f"- Tools used: {', '.join(detail['tools']) or 'none'}",
            "",
            "The answer of this failing run:",
            "",
            f"> {detail['answer'][:600]}",
            "",
        ]

    lines += [
        "",
        "## Method",
        "",
        "- Expected answers are calculated from the database with fixed code, "
        "so they are always correct.",
        "- Automatic checks: expected names and numbers in the answer, expected tool used, "
        "no tools for off-topic questions, honest answer when data is missing, "
        "and blocking of misuse.",
        "- The AI judge (DeepEval GEval) scores answer quality and whether every claim is "
        "supported by the tool results, for the first run of each question. "
        "A different model family judges, to reduce self-bias.",
        f"- Each question runs {args.repeats} time(s), each in a fresh conversation "
        "with empty memory. A question counts as passed only if it passed every run.",
    ]
    report = OUTPUT_DIR / "report.md"
    report.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return report


if __name__ == "__main__":
    arguments = parse_arguments()
    results = run(arguments)
    path = write_report(results, arguments)
    print(f"\nReport written to {path}")
