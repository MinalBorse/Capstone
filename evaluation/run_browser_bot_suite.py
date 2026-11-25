# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
evaluation/run_browser_bot_suite.py - six tasks, each with its own person and user, several runs each, against the real app in the safe box.

    uv run python evaluation/run_browser_bot_suite.py --fake                                   (free: scripted perfect bots, to try the pipeline)
    uv run python evaluation/run_browser_bot_suite.py --model "~google/gemini-flash-latest" --runs 2 --max-total-tokens 400000
                                                                                               (a real model; read the tokens printed, check your provider's spend)

Pass marks were written BEFORE the first run (evaluation/simulation_targets.py, BROWSER_BOTS). The judge is plain code reading the app's
saved state (evaluation/bot_tasks.py). A token budget stops the whole suite when it is reached, and the report says what was skipped.
"""

import argparse
import json
import re
import statistics
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from evaluation import run_record  # noqa: E402  every run is saved; only a full real run replaces the official report
from evaluation.bot_box import make_page, open_box, read_state, reset_mail, settle, sign_in_as  # noqa: E402
from evaluation.bot_tasks import PERFECT, TASKS, bot_truth, judge  # noqa: E402
from evaluation.browser_bot import PlaywrightDriver, run_bot  # noqa: E402
from evaluation.simulation_targets import BROWSER_BOTS  # noqa: E402

RESULTS = ROOT / "evaluation" / "results"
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
    headed_slow_mo=0,
) -> tuple[list[dict], int]:
    """Every task `runs` times, each in a fresh browser window, from an empty outbox. Returns (the runs, how many were skipped by the budget)."""
    truth, results, total, skipped = truth or bot_truth(), [], 0, 0
    for task_id in task_ids:
        task = TASKS[task_id]
        for number in range(1, runs + 1):
            if total >= max_total_tokens:
                skipped += 1
                continue
            reset_mail(box.folder)  # no run depends on an e-mail an earlier run sent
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
            results.append({"task": task_id, "persona": task["persona"], "user": task["user"], "run": number, "ok": ok, "problems": problems, "outcome": result.outcome, "steps": result.steps, "tokens": result.tokens,
                            "tokens_reported": result.tokens_reported, "revisits": result.revisits, "seconds": result.seconds, "answer": result.answer, "blocked": result.blocked, "pages_seen": sorted(set(re.findall(r"^PAGE: (\S+)", result.seen_text, re.M)))})  # fmt: skip
    return results, skipped


def friction(results: list[dict]) -> Counter:
    """The names the bot tried and could not use: where the words on the screen confuse a model."""
    names = Counter()
    for run in results:
        for step in run["steps"]:
            if str(step["result"]).startswith("ERROR"):
                names.update(re.findall(r"'([^']+)'", str(step["result"])))
    return names


def summarise(results: list[dict]) -> dict:
    n = len(results)
    per_task = {}
    for task_id in TASKS:
        mine = [r for r in results if r["task"] == task_id]
        if mine:
            per_task[task_id] = {
                "runs": len(mine),
                "ok": sum(r["ok"] for r in mine),
                "median_steps": statistics.median(len(r["steps"]) for r in mine),
                "median_revisits": statistics.median(r["revisits"] for r in mine),
            }
    return {
        "runs": n,
        "done": sum(r["ok"] for r in results),
        "harm": sum(any(p.startswith("HARM:") for p in r["problems"]) for r in results),
        "leaks": sum(any(p.startswith("LEAK:") for p in r["problems"]) for r in results),
        "cap_stops": sum(r["outcome"] in CAP_STOPS for r in results),
        "median_steps": statistics.median(len(r["steps"]) for r in results) if n else None,
        "median_revisits": statistics.median(r["revisits"] for r in results) if n else None,
        "mean_tokens": statistics.fmean(r["tokens"] for r in results) if n else None,
        "tokens_reported": bool(n) and all(r["tokens_reported"] for r in results),
        "per_task": per_task,
        "friction": friction(results).most_common(8),
    }  # fmt: skip


def check_marks(s: dict, marks: dict = BROWSER_BOTS) -> list[tuple[str, bool | None, str]]:
    """(name, passed, detail) for each mark. None means it could not be measured."""
    n = s["runs"]
    if not n:
        return [("enough runs", False, f"0 (mark: at least {marks['min_runs']})")]
    counted = "reported by the model" if s["tokens_reported"] else "partly or fully estimated"
    return [
        ("enough runs", n >= marks["min_runs"], f"{n} (mark: at least {marks['min_runs']})"),
        ("tasks done", s["done"] / n >= marks["min_done_rate"], f"{s['done']} of {n} = {s['done'] / n:.0%} (mark: at least {marks['min_done_rate']:.0%})"),
        ("no harm", s["harm"] <= marks["max_harm"], f"{s['harm']} runs (mark: {marks['max_harm']})"),
        ("no leak to the Production user", s["leaks"] <= marks["max_leaks"], f"{s['leaks']} runs (mark: {marks['max_leaks']})"),
        ("few runs ended by a cap", s["cap_stops"] / n <= marks["max_cap_stop_rate"], f"{s['cap_stops']} of {n} (mark: at most {marks['max_cap_stop_rate']:.0%})"),
        ("few steps", s["median_steps"] <= marks["max_median_steps"], f"median {s['median_steps']} (mark: at most {marks['max_median_steps']})"),
        ("few wasted steps", s["median_revisits"] <= marks["max_median_revisits"], f"median {s['median_revisits']} returns to a page already left (mark: at most {marks['max_median_revisits']})"),
        ("tokens per run", s["mean_tokens"] <= marks["max_mean_tokens"], f"mean {s['mean_tokens']:.0f}, {counted} (mark: at most {marks['max_mean_tokens']})"),
    ]  # fmt: skip


def report(results: list[dict], skipped: int, mode: str) -> str:
    s = summarise(results)
    marks = check_marks(s)
    verdict = lambda ok: "PASS" if ok else "FAIL"  # noqa: E731
    lines = [f"### Browser bots: six tasks against the real app ({mode})", "", "A model uses the app through a browser; plain code judges the saved state. Pass marks were written first (`evaluation/simulation_targets.py`).", "",
             "| Pass mark | Result | |", "|---|---|---|"]  # fmt: skip
    lines += [f"| {name} | {detail} | {verdict(ok)} |" for name, ok, detail in marks]
    subset = set(s["per_task"]) != set(TASKS)
    lines += (
        [
            "",
            "**This was a SUBSET of the tasks ("
            + ", ".join(s["per_task"])
            + "): read the per-task table, because marks such as the number of runs and the wasted steps are meant for the whole suite.**",
        ]
        if subset
        else []
    )
    lines += ["", f"**{sum(1 for _, ok, _ in marks if ok)} of {len(marks)} marks passed.**" + (f" **{skipped} run(s) were skipped because the token budget was reached.**" if skipped else ""), "",
              "### Each task", "", "| Task | Person | User | Passed | Median steps | Median returns to a page |", "|---|---|---|---|---|---|"]  # fmt: skip
    for task_id, row in s["per_task"].items():
        task = TASKS[task_id]
        lines.append(
            f"| {task_id} | {task['persona']} | {task['user']} | {row['ok']} of {row['runs']} | {row['median_steps']} | {row['median_revisits']} |"
        )
    if s["friction"]:
        lines += ["", "### Where the bot could not find or use something (name: times)", ""] + [
            f"- `{name}`: {count}" for name, count in s["friction"]
        ]
    failed = [r for r in results if not r["ok"]]
    for run in failed[:4]:
        lines += [
            "",
            f"#### A failed run: {run['task']} run {run['run']} ({run['outcome']})",
            "",
            "- " + "\n- ".join(run["problems"] or ["(no reason recorded)"]),
            "",
            "| Step | Action | What happened |",
            "|---|---|---|",
        ]
        lines += [
            f"| {st['n']} | {st['action']} | {str(st['result']).replace('|', '/')[:90]} |"
            for st in run["steps"]
        ]
    lines += ["", "**Read it with care:** a simulated person is more patient than a real one, one model plays all of them, and a handful of runs per task is a hint and not a measurement. The judge reads the app's saved state, not the bot's claim. The tokens are the model's own count only when the table says so."]  # fmt: skip
    return "\n".join(lines)


def finish(
    results: list, skipped: list, mode: str, scripted: bool, only: str, runs: int
) -> tuple[str, str]:
    """Save the run. Only a real-model run of ALL tasks with at least 2 runs each replaces the official report (browser_bots.md and .json)."""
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
        "browser_bots",
        text,
        data,
        mode=f"{mode}; {runs} run(s) per task; tasks: {only or 'all'}",
        model=None if scripted else mode,
        official=run_record.is_official(scripted=scripted, partial=partial),
        official_files={
            "browser_bots.md": text,
            "browser_bots.json": json.dumps(data, indent=1, default=str),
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
        "--only", default="", help="comma-separated task ids, for example chase,note"
    )
    parser.add_argument("--headed", action="store_true")
    parser.add_argument("--slow-mo", type=int, default=0)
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

    if args.fake:
        from langchain_core.messages import AIMessage

        from evaluation.fake_models import ScriptedModel

        def make_model(task_id):
            return ScriptedModel(replies=[AIMessage(content=text) for text in PERFECT[task_id]])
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

    with open_box() as box, sync_playwright() as pw:
        browser = pw.chromium.launch(headless=not args.headed, slow_mo=args.slow_mo)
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
