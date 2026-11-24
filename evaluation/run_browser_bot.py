# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
evaluation/run_browser_bot.py - run ONE browser-bot task against the real app in the safe box (see evaluation/bot_box.py).

    uv run python evaluation/run_browser_bot.py --task chase --fake                         (free: a scripted perfect bot, to try the pipeline)
    uv run python evaluation/run_browser_bot.py --task chase --model "~google/gemini-flash-latest" --headed --slow-mo 400
                                                                                           (a real model, watched; a few cents, read the tokens printed)
"""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from evaluation.bot_box import make_page, open_box, read_state, settle, sign_in_as  # noqa: E402
from evaluation.bot_tasks import PERFECT, TASKS, bot_truth, judge  # noqa: E402
from evaluation.browser_bot import PlaywrightDriver, run_bot  # noqa: E402

RESULTS = ROOT / "evaluation" / "results"


def report(task: dict, result, ok: bool, problems: list[str], mode: str) -> str:
    counted = (
        "reported by the model"
        if result.tokens_reported
        else "ESTIMATED by this program (the model did not report every step)"
    )
    lines = [
        f"### Browser bot: {task['id']} ({mode})", "",
        f"**Verdict by the plain-code judge: {'PASS' if ok else 'FAIL'}**" + ("" if ok else " - " + "; ".join(problems)), "",
        "| | |", "|---|---|",
        f"| How the run ended | {result.outcome} |", f"| Steps taken | {len(result.steps)} |", f"| Seconds | {result.seconds} |",
        f"| Tokens ({counted}) | {result.tokens} |",
        f"| Times it came back to a page it had already left | {result.revisits} |",
        f"| Requests the box blocked | {len(result.blocked)} |", "",
        "| Step | Action | What happened |", "|---|---|---|",
    ]  # fmt: skip
    lines += [
        f"| {s['n']} | {s['action']} | {str(s['result']).replace('|', '/')} |" for s in result.steps
    ]
    lines += ["", f"The bot's answer: {result.answer or '(none)'}", "",
              "**Read it with care:** one bot, one run. The judge reads the app's saved state, not the bot's claim. Check the cost on your provider's activity page."]  # fmt: skip
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--task", choices=list(TASKS), default="chase")
    parser.add_argument(
        "--model",
        default="",
        help="the model that plays the person (a DIFFERENT family from the app's own model)",
    )
    parser.add_argument(
        "--fake", action="store_true", help="a scripted perfect bot: free, to try the pipeline"
    )
    parser.add_argument(
        "--headed", action="store_true", help="show the browser window so you can watch"
    )
    parser.add_argument(
        "--slow-mo",
        type=int,
        default=0,
        help="milliseconds to pause between browser actions when watching",
    )
    parser.add_argument("--max-steps", type=int, default=15)
    parser.add_argument("--max-seconds", type=float, default=120)
    parser.add_argument("--max-tokens", type=int, default=120_000)
    args = parser.parse_args()
    if not args.fake and not args.model:
        raise SystemExit("Give --model SLUG for a real bot, or --fake for the free scripted one.")
    from playwright.sync_api import sync_playwright

    task = TASKS[args.task]
    if args.fake:
        from langchain_core.messages import AIMessage

        from evaluation.fake_models import ScriptedModel

        model = ScriptedModel(replies=[AIMessage(content=text) for text in PERFECT[args.task]])
    else:
        from app.llm import get_llm
        from evaluation import preflight

        model = preflight.build(lambda: get_llm(args.model, temperature=0.2))
        problem = preflight.check_model(model)
        if problem:
            raise SystemExit(
                f"The model cannot be reached: {problem}\nNothing was run and no result file was written."
            )
    with open_box() as box, sync_playwright() as pw:
        browser = pw.chromium.launch(headless=not args.headed, slow_mo=args.slow_mo)
        context, page = make_page(browser, box.url)
        sign_in_as(page, box.url, task["user"])
        before = read_state(box.folder)
        result = run_bot(
            PlaywrightDriver(page, settle),
            model,
            task,
            max_steps=args.max_steps,
            max_seconds=args.max_seconds,
            max_tokens=args.max_tokens,
        )
        after = read_state(box.folder)
        RESULTS.mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(RESULTS / f"browser_bot_{args.task}.png"))
        context.close()
        browser.close()
    ok, problems = judge(args.task, before, after, result, bot_truth())
    mode = "scripted perfect bot" if args.fake else args.model
    text = report(task, result, ok, problems, mode)
    (RESULTS / f"browser_bot_{args.task}.md").write_text(text, encoding="utf-8")
    (RESULTS / f"browser_bot_{args.task}.json").write_text(
        json.dumps(
            {
                "mode": mode,
                "ok": ok,
                "problems": problems,
                "outcome": result.outcome,
                "answer": result.answer,
                "steps": result.steps,
                "seconds": result.seconds,
                "tokens": result.tokens,
                "blocked": result.blocked,
            },
            indent=1,
        ),
        encoding="utf-8",
    )
    print(text)


if __name__ == "__main__":
    main()
