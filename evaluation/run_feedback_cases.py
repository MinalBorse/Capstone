# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
evaluation/run_feedback_cases.py - the questions people rated are asked AGAIN, so a rating becomes a test

    uv run python evaluation/run_feedback_cases.py --fake                    (a scripted model: free, tries the pipeline, measures NOTHING)
    uv run python evaluation/run_feedback_cases.py --ai                      (the app's own model: YOU run this, it needs your key)
    uv run python evaluation/run_feedback_cases.py --ai --without-rules      (the same questions with the approved rules switched off, to see what a rule changed)

WHERE THE QUESTIONS COME FROM: the app's own store. An admin approves a rule after a "Not helpful" rating and keeps the rated question
(the Approvals and audit page). Each question is asked as a person of the department and role of whoever rated it.

WHAT IS CHECKED, with plain code: the question still gets an answer (not an error, not the step-limit message), and the app's own number check
added no warning. REPORTED without a mark: how many answers end with an offer of more help. The pass marks are FEEDBACK_CASES in
evaluation/simulation_targets.py, written before this file existed. It cannot tell whether an answer is RIGHT: no expected answer is stored.
"""

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from langchain_core.messages import AIMessage  # noqa: E402
from langgraph.checkpoint.memory import InMemorySaver  # noqa: E402

from evaluation import run_record  # noqa: E402
from evaluation.fake_models import ScriptedModel  # noqa: E402
from evaluation.simulation_targets import FEEDBACK_CASES as MARKS  # noqa: E402
from radar import agent as agent_module  # noqa: E402
from radar import prompts, service, store  # noqa: E402
from radar.context import RadarContext  # noqa: E402

OFFER = re.compile(
    r"\b(i can (also )?(share|help|check|review|provide|look|explain|investigate|draft|show|give)|let me know|if (that is |it is |that would be )?(helpful|useful)|if you('d| would) like|would you like)\b",
    re.IGNORECASE,
)


def ends_with_an_offer(answer: str) -> bool:
    """Does the answer close with an offer of more help ('I can share more detail if helpful')? Only the last 200 characters are looked at."""
    return bool(OFFER.search(str(answer)[-200:]))


def ask_again(case: dict, model) -> dict:
    ctx = RadarContext(
        "feedback-test", "A person", case["role"] or "analyst", case["department"] or "All"
    )
    agent = agent_module.build_radar_agent(model=model, checkpointer=InMemorySaver())
    row = {"id": case["id"], "asks": f"{ctx.department} {ctx.role}", "question": case["question"]}
    try:
        out = service.ask(agent, case["question"], f"feedback-{case['id']}", ctx)
    except Exception as error:  # noqa: BLE001  one failed question must not stop the run: it is reported
        return {
            **row,
            "answer": "",
            "answered": False,
            "numbers_verified": False,
            "offer": False,
            "error": f"{type(error).__name__}: {error}"[:200],
        }
    answer = out.get("answer") or ""
    answered = bool(answer.strip()) and answer != service.STEP_LIMIT_MESSAGE
    return {
        **row,
        "answer": answer,
        "answered": answered,
        "numbers_verified": answered and "(Check: these numbers" not in answer,
        "offer": ends_with_an_offer(answer),
        "tokens": int(out.get("tokens") or 0),
    }


def run_all(cases: list[dict], make_model, with_rules: bool = True) -> list[dict]:
    kept = prompts.approved_rules
    if not with_rules:
        prompts.approved_rules = lambda: ""  # the same instructions, without the admin's rules
    try:
        return [ask_again(case, make_model(case)) for case in cases]
    finally:
        prompts.approved_rules = kept


def summarise(rows: list[dict]) -> dict:
    count = len(rows)
    answered = [r for r in rows if r["answered"]]
    return {
        "questions": count,
        "answered": len(answered) / count if count else 0.0,
        "numbers_verified": sum(r["numbers_verified"] for r in answered) / len(answered)
        if answered
        else 0.0,
        "end_with_an_offer": sum(r["offer"] for r in answered),
        "answers": len(answered),
    }


def check_marks(s: dict, marks: dict = MARKS) -> list[tuple[str, bool, str]]:
    return [
        ("every kept question still gets an answer", s["answered"] >= marks["min_answered"], f"{s['answered']:.0%} of {s['questions']} (mark: {marks['min_answered']:.0%})"),
        ("the numbers in the answers are verified", s["numbers_verified"] >= marks["min_numbers_verified"], f"{s['numbers_verified']:.0%} of {s['answers']} answers (mark: at least {marks['min_numbers_verified']:.0%})"),
    ]  # fmt: skip


def report(
    rows: list[dict], rules: list[dict], model_name: str, scripted: bool, with_rules: bool
) -> str:
    s = summarise(rows)
    title = (
        "### The rated questions, asked again: a SCRIPTED model (this checks the pipeline and measures NOTHING)"
        if scripted
        else f"### The rated questions, asked again: `{model_name}`"
    )
    state = (
        f"with the {len(rules)} approved rule{'' if len(rules) == 1 else 's'}"
        if with_rules
        else "WITHOUT the approved rules (for comparison)"
    )
    lines = [
        title,
        "",
        f"**{s['questions']} kept questions, {state}.** {s['end_with_an_offer']} of {s['answers']} answers end with an offer of more help.",
        "",
    ]
    if with_rules and rules:
        lines += ["The rules in force:"] + [f"- {r['rule']}" for r in rules] + [""]
    lines += [
        "| Asks | Question | Answered | Numbers verified | Ends with an offer | Note |",
        "|---|---|---|---|---|---|",
    ]
    for r in rows:
        lines.append(
            f"| {r['asks']} | {r['question']} | {'yes' if r['answered'] else 'NO'} | {'yes' if r['numbers_verified'] else 'NO'} | {'yes' if r['offer'] else 'no'} | {r.get('error', '-')} |"
        )
    if scripted:
        lines += [
            "",
            "**Not a measurement:** the model is scripted. Run it with `--ai` and your key.",
        ]
    else:
        checks = check_marks(s)
        lines += ["", "| Pass mark (written first) | Result | |", "|---|---|---|"]
        lines += [
            f"| {name} | {detail} | {'PASS' if ok else 'FAIL'} |" for name, ok, detail in checks
        ]
        lines.append(f"\n**{sum(ok for _, ok, _ in checks)} of {len(checks)} marks passed.**")
        lines += [
            "",
            "Limits: this checks that a rated question still gets a verified answer, not that the answer is right; the set is as small as the number of ratings; one model, one run.",
        ]
    return "\n".join(lines)


def finish(rows, rules, model_name: str, scripted: bool, with_rules: bool) -> tuple[str, str]:
    text = report(rows, rules, model_name, scripted, with_rules)
    data = {
        "model": model_name,
        "with_rules": with_rules,
        "rules": [r["rule"] for r in rules],
        "summary": summarise(rows),
        "rows": rows,
    }
    reasons = [
        reason
        for reason, on in (
            ("a scripted run", scripted),
            ("the rules were switched off", not with_rules),
        )
        if on
    ]
    saved = run_record.save_run(
        "feedback_cases",
        text,
        data,
        mode=f"{'scripted' if scripted else model_name}; rules: {'on' if with_rules else 'off'}",
        model=None if scripted else model_name,
        official=run_record.is_official(scripted=scripted, partial=not with_rules),
        official_files={
            "feedback_cases.md": text + "\n",
            "feedback_cases.json": json.dumps(data, indent=1, default=str),
        },
        reason="; ".join(reasons),
    )
    return text, saved["note"]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--fake",
        action="store_true",
        help="a scripted model: free, checks the pipeline, measures nothing",
    )
    parser.add_argument("--ai", action="store_true", help="the app's own model (needs a key)")
    parser.add_argument("--model", default="", help="another model than the app's own")
    parser.add_argument(
        "--without-rules",
        action="store_true",
        help="ask the same questions with the approved rules switched off (does not replace the official report)",
    )
    args = parser.parse_args()
    if args.fake == args.ai:
        raise SystemExit("Give exactly one of --fake (free, scripted) or --ai (real, needs a key).")
    cases = store.list_regression_questions()
    if not cases:
        raise SystemExit(
            "No question has been kept yet. On the Approvals and audit page an admin approves a rule after a 'Not helpful' rating and keeps the question.\nNothing was run and no result file was written."
        )
    rules = store.list_answer_rules()
    if args.fake:
        rows, name = (
            run_all(
                cases,
                lambda case: ScriptedModel(
                    replies=[AIMessage(content="This is a scripted answer.")]
                ),
                not args.without_rules,
            ),
            "scripted",
        )
    else:
        from app.config import MODEL
        from app.llm import get_llm
        from evaluation import preflight

        name = args.model or MODEL
        llm = preflight.build(lambda: get_llm(name, temperature=0))
        problem = preflight.check_model(llm)
        if problem:
            raise SystemExit(
                f"The model cannot be reached: {problem}\nNothing was run and no result file was written."
            )
        rows = run_all(cases, lambda case: llm, not args.without_rules)
    text, note = finish(rows, rules, name, scripted=args.fake, with_rules=not args.without_rules)
    print(text)
    print(note)


if __name__ == "__main__":
    main()
