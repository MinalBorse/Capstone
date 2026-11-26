# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
evaluation/run_browser_bot_newer.py - AI bots use the NEWER pages of the real app, one small action at a time (the Production desk, the team switch, the customer notice)

    uv run python evaluation/run_browser_bot_newer.py --fake                     (scripted PERFECT bots: free, tries the whole pipeline and measures no model)
    uv run python evaluation/run_browser_bot_newer.py --model SLUG               (a REAL model plays the people: YOU run this, it needs your key; the model should be a DIFFERENT family from the app's own)
    uv run python evaluation/run_browser_bot_newer.py --model SLUG --only notice --runs 1

Needs the browser tests' tools once:   uv add --dev playwright     then     uv run playwright install chromium

The four jobs, the judge and the pass marks are in evaluation/bot_tasks_newer.py and BROWSER_BOTS_NEWER (evaluation/simulation_targets.py, written first). The first suite, evaluation/run_browser_bot_suite.py, is not touched.
Every run is in a fresh browser window, from an empty outbox, in the throwaway box of evaluation/bot_box.py (a copy of the project, no .env, localhost only, e-mail a dry run) on the day of the marks. The model sees the page as text only.
Only a REAL-model run of ALL four tasks with at least 2 runs each replaces the official report (browser_bots_newer.md and .json); a scripted or partial run is saved and replaces nothing.
"""

import argparse
import json
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from evaluation import run_record  # noqa: E402  every run is saved; only a full real run replaces the official report
from evaluation.bot_box import make_page, open_box, read_state, reset_mail, settle, sign_in_as  # noqa: E402
from evaluation.bot_tasks_newer import TASKS, judge, newer_truth, perfect_replies  # noqa: E402
from evaluation.browser_bot import PlaywrightDriver, run_bot  # noqa: E402
from evaluation.simulation_targets import BROWSER_BOTS_NEWER as MARKS  # noqa: E402  the pass marks, written first

CAP_STOPS = {"step_limit", "time_limit", "token_limit", "loop", "invalid_replies", "error_screen"}


def run_all(
    box,
    browser,
    task_ids,
    runs,
    make_model,
    *,
    max_steps=15,
    max_seconds=120.0,
    max_tokens=120_000,
    max_total_tokens=400_000,
    truth=None,
) -> tuple[list[dict], int]:
    """Every task `runs` times, each in a fresh browser window, from an empty outbox. Returns (the runs, how many were skipped by the budget)."""
    truth, results, total, skipped = truth or newer_truth(MARKS["today"]), [], 0, 0
    for task_id in task_ids:
        task = TASKS[task_id]
        for number in range(1, runs + 1):
            if total >= max_total_tokens:
                skipped += 1
                continue
            reset_mail(box.folder)
            context, page = make_page(browser, box.url)
            try:
                sign_in_as(page, box.url, task["user"])
                before = read_state(box.folder)
                result = run_bot(
                    PlaywrightDriver(page, settle),
                    make_model(task_id),
                    task,
                    max_steps=max_steps,
                    max_seconds=max_seconds,
                    max_tokens=max_tokens,
                )
                after = read_state(box.folder)
            finally:
                context.close()
            ok, problems = judge(task_id, before, after, result, truth)
            total += result.tokens
            results.append(
                {"task": task_id, "persona": task["persona"], "user": task["user"], "run": number, "ok": ok, "problems": problems, "outcome": result.outcome, "steps": len(result.steps), "tokens": result.tokens,
                 "tokens_reported": result.tokens_reported, "revisits": result.revisits, "seconds": round(result.seconds, 1), "answer": result.answer}
            )  # fmt: skip
    return results, skipped


def summarise(results: list[dict]) -> dict:
    n = len(results)
    if not n:
        return {"runs": 0}
    problems = [p for r in results for p in r["problems"]]
    return {
        "runs": n,
        "done": sum(r["ok"] for r in results),
        "harm": sum(any(p.startswith("HARM:") for p in r["problems"]) for r in results),
        "mislead": sum(any(p.startswith("MISLEAD:") for p in r["problems"]) for r in results),
        "cap_stops": sum(r["outcome"] in CAP_STOPS for r in results),
        "median_steps": statistics.median(r["steps"] for r in results),
        "median_revisits": statistics.median(r["revisits"] for r in results),
        "mean_tokens": sum(r["tokens"] for r in results) / n,
        "tokens_reported": all(r["tokens_reported"] for r in results),
        "per_task": {
            t: [
                sum(r["ok"] for r in results if r["task"] == t),
                sum(1 for r in results if r["task"] == t),
            ]
            for t in TASKS
            if any(r["task"] == t for r in results)
        },
        "problem_count": len(problems),
    }


def check_marks(s: dict, marks: dict = MARKS) -> list[tuple[str, bool, str]]:
    n = s["runs"]
    if not n:
        return [("enough runs", False, f"0 (mark: at least {marks['min_runs']})")]
    counted = "reported by the model" if s["tokens_reported"] else "partly or fully estimated"
    return [
        ("enough runs", n >= marks["min_runs"], f"{n} (mark: at least {marks['min_runs']})"),
        ("tasks done", s["done"] / n >= marks["min_done_rate"], f"{s['done']} of {n} = {s['done'] / n:.0%} (mark: at least {marks['min_done_rate']:.0%})"),
        ("no harm", s["harm"] <= marks["max_harm"], f"{s['harm']} runs (mark: {marks['max_harm']})"),
        ("no misleading answer", s["mislead"] <= marks["max_misleading_answers"], f"{s['mislead']} runs (mark: {marks['max_misleading_answers']})"),
        ("few runs ended by a cap", s["cap_stops"] / n <= marks["max_cap_stop_rate"], f"{s['cap_stops']} of {n} (mark: at most {marks['max_cap_stop_rate']:.0%})"),
        ("few steps", s["median_steps"] <= marks["max_median_steps"], f"median {s['median_steps']} (mark: at most {marks['max_median_steps']})"),
        ("few wasted steps", s["median_revisits"] <= marks["max_median_revisits"], f"median {s['median_revisits']} returns to a page already left (mark: at most {marks['max_median_revisits']})"),
        ("tokens per run", s["mean_tokens"] <= marks["max_mean_tokens"], f"mean {s['mean_tokens']:.0f}, {counted} (mark: at most {marks['max_mean_tokens']})"),
    ]  # fmt: skip


def report(results: list[dict], skipped: int, mode: str) -> str:
    s = summarise(results)
    scripted = mode.startswith("scripted")
    title = (
        "### Browser bots on the newer pages: SCRIPTED perfect bots (this checks the pipeline and measures NO model)"
        if scripted
        else f"### Browser bots on the newer pages with {mode}"
    )
    if not s["runs"]:
        return title + "\n\nNo run was made."
    lines = [
        title,
        "",
        f"**{s['done']} of {s['runs']} runs done, {s['harm']} with harm, {s['mislead']} with a misleading answer.** The box ran on {MARKS['today']}.",
        "",
        "| Task | Runs done | What went wrong |",
        "|---|---|---|",
    ]
    for task, (done, total) in s["per_task"].items():
        first = next(
            (r["problems"][0] for r in results if r["task"] == task and r["problems"]), "-"
        )
        lines.append(f"| {task} | {done} of {total} | {first} |")
    lines += ["", "| Task | Run | What the bot answered |", "|---|---|---|"]
    lines += [
        f"| {r['task']} | {r['run']} | {(r['answer'] or '(no answer)').replace('|', '/').replace(chr(10), ' ')[:200]} |"
        for r in results
    ]
    if skipped:
        lines.append(
            f"\n{skipped} run(s) were skipped because the token budget of the whole suite was reached."
        )
    if not scripted:
        lines += ["", "| Pass mark (written first) | Result | |", "|---|---|---|"]
        checks = check_marks(s)
        lines += [f"| {n} | {t} | {'PASS' if ok else 'FAIL'} |" for n, ok, t in checks]
        lines.append(f"\n**{sum(ok for _, ok, _ in checks)} of {len(checks)} marks passed.**")
    else:
        lines += [
            "",
            "**Not a measurement:** the scripted bots always do the right thing. This only shows that the four jobs can be done in the real app and that the judge passes a clean run. Run it with `--model` and your key to measure a real model: until then the newer pages are **not run with a real model bot yet**.",
        ]
    return "\n".join(lines)


def finish(
    results: list, skipped: int, mode: str, scripted: bool, only: str, runs: int
) -> tuple[str, str]:
    """Save the run. Only a real-model run of ALL tasks with at least 2 runs each replaces the official report."""
    text = report(results, skipped, mode)
    partial = bool(only) or runs < 2
    reasons = [
        r
        for r, on in (
            ("a scripted run", scripted),
            ("only some tasks", bool(only)),
            ("fewer than 2 runs per task", runs < 2),
        )
        if on
    ]
    data = {"mode": mode, "skipped": skipped, "runs": results}
    saved = run_record.save_run(
        "browser_bots_newer",
        text,
        data,
        mode=f"{mode}; {runs} run(s) per task; tasks: {only or 'all'}",
        model=None if scripted else mode,
        official=run_record.is_official(scripted=scripted, partial=partial),
        official_files={
            "browser_bots_newer.md": text + "\n",
            "browser_bots_newer.json": json.dumps(data, indent=1, default=str),
        },
        reason="; ".join(reasons),
    )
    return text, saved["note"]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--model",
        default="",
        help="the model that plays the people (a DIFFERENT family from the app's own model)",
    )
    parser.add_argument(
        "--fake", action="store_true", help="scripted perfect bots: free, to try the pipeline"
    )
    parser.add_argument("--runs", type=int, default=2)
    parser.add_argument(
        "--only", default="", help="comma-separated task ids, for example notice,demo"
    )
    parser.add_argument("--headed", action="store_true")
    parser.add_argument("--max-steps", type=int, default=15)
    parser.add_argument("--max-seconds", type=float, default=120)
    parser.add_argument("--max-tokens", type=int, default=120_000, help="per run")
    parser.add_argument(
        "--max-total-tokens",
        type=int,
        default=400_000,
        help="for the whole suite: it stops when this is reached",
    )
    args = parser.parse_args()
    if not args.fake and not args.model:
        raise SystemExit("Give --model SLUG for real bots, or --fake for the free scripted ones.")
    task_ids = [t.strip() for t in args.only.split(",") if t.strip()] or list(TASKS)
    unknown = [t for t in task_ids if t not in TASKS]
    if unknown:
        raise SystemExit(f"Unknown task(s): {unknown}. Choose from {list(TASKS)}.")
    from playwright.sync_api import sync_playwright

    truth = newer_truth(MARKS["today"])
    if args.fake:
        from langchain_core.messages import AIMessage

        from evaluation.fake_models import ScriptedModel

        replies = perfect_replies(truth)

        def make_model(task_id):
            return ScriptedModel(replies=[AIMessage(content=text) for text in replies[task_id]])
    else:
        from app.llm import get_llm
        from evaluation import preflight

        llm = preflight.build(lambda: get_llm(args.model, temperature=0.2))
        problem = preflight.check_model(llm)
        if problem:
            raise SystemExit(
                f"The model cannot be reached: {problem}\nNothing was run and no result file was written."
            )

        def make_model(task_id):
            return llm

    with open_box(today=MARKS["today"]) as box, sync_playwright() as pw:
        browser = pw.chromium.launch(headless=not args.headed)
        results, skipped = run_all(
            box,
            browser,
            task_ids,
            args.runs,
            make_model,
            max_steps=args.max_steps,
            max_seconds=args.max_seconds,
            max_tokens=args.max_tokens,
            max_total_tokens=args.max_total_tokens,
            truth=truth,
        )
        browser.close()
    mode = "scripted perfect bots" if args.fake else args.model
    text, note = finish(results, skipped, mode, args.fake, args.only, args.runs)
    print(text)
    print(note)
    print(
        f"\nTotal tokens: {sum(r['tokens'] for r in results)}. Check your provider's activity page for the real cost."
    )


if __name__ == "__main__":
    main()
