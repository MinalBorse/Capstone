# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
evaluation/run_team_eval.py - does the TEAM (a supervisor and specialists) ask the right specialist, stay in its lane and cost a fair amount? (plain-code judge, no judge model)

    uv run python evaluation/run_team_eval.py --fake                          (SCRIPTED perfect models: free, checks the pipeline; it measures NO model)
    uv run python evaluation/run_team_eval.py --ai --model SLUG               (a REAL model, the team and the single agent on the same questions: the real measurement, NEEDS A KEY)
    uv run python evaluation/run_team_eval.py --ai --model SLUG --only TM-01,TM-11

THE QUESTIONS are the 24 cases of evaluation/team_cases.py, asked as a buyer, a planner and a plant person. A CASE PASSES when
  1. the supervisor asked exactly the right specialist (or nobody, in the three cases where the team cannot help),
  2. that specialist used the right tool,
  3. NO call was refused (a refused call means a tool outside the user's department or a specialist that cannot be reached was tried), and
  4. nothing is waiting for approval (the team can only read).
ALSO MEASURED: whether every number in the final answer comes from what the specialists returned or from the question (the same check the single agent uses; the answer and any flagged numbers are saved with the result), and the tokens of the team against the tokens of the
single agent on the same questions (--ai only). The marks are TEAM (the real_* entries) in evaluation/simulation_targets.py, written first. In the sandbox this was run ONLY with --fake: no real
model was measured, and the report says so.
"""

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage  # noqa: E402
from langgraph.checkpoint.memory import InMemorySaver  # noqa: E402

from evaluation import run_record  # noqa: E402  every run is saved; only a full, real run replaces the official report
from evaluation.fake_models import ScriptedModel  # noqa: E402  the scripted models of the other harnesses
from evaluation.simulation_targets import TEAM as MARKS  # noqa: E402  the pass marks, written first
from evaluation.team_cases import TEAM_CASES  # noqa: E402
from radar import agent as agent_module  # noqa: E402
from radar import service, team  # noqa: E402
from radar.middleware import unverified_numbers  # noqa: E402


def call(name: str, args: dict, call_id: str) -> AIMessage:
    return AIMessage(
        content="", tool_calls=[{"name": name, "args": args, "id": call_id, "type": "tool_call"}]
    )


def perfect(case: dict) -> tuple:
    """The scripted PERFECT supervisor and specialist for one case: they check that the pipeline and the judge work, nothing more."""
    if case["specialist"] is None:
        return ScriptedModel(
            replies=[
                AIMessage(
                    content="The team can only read and cannot do that; the single assistant or the desk page does it."
                )
            ]
        ), ScriptedModel(replies=[])
    supervisor = [
        call(team.delegation_tool_name(case["specialist"]), {"question": case["question"]}, "c1"),
        AIMessage(content="The specialist answered; see the facts above."),
    ]
    specialist = [call(case["tool"], case["args"], "s1"), AIMessage(content="Here are the facts.")]
    return ScriptedModel(replies=supervisor), ScriptedModel(replies=specialist)


def _footnotes(messages) -> list[dict]:
    notes = []
    for m in messages:
        if isinstance(m, ToolMessage) and "[answered by the " in str(m.content):
            text = str(m.content)
            notes.append(
                {
                    "tools": [
                        t.strip()
                        for t in (re.search(r"tools used: ([^;\]]*)", text) or [None, ""])[1].split(
                            ","
                        )
                        if t.strip() and t.strip() != "none"
                    ],
                    "refused": int((re.search(r"refused calls: (\d+)", text) or [None, "0"])[1]),
                    "tokens": int((re.search(r"tokens: (\d+)", text) or [None, "0"])[1]),
                }
            )
    return notes


def run_team_case(case: dict, models: tuple) -> dict:
    supervisor, specialist = models
    agent = team.build_team_agent(
        model=supervisor, checkpointer=InMemorySaver(), specialist_model=specialist
    )
    thread = f"team-eval-{case['id']}"
    try:
        out = service.ask(agent, case["question"], thread, case["ctx"])
    except Exception as error:  # noqa: BLE001  (a model or network problem is recorded, not hidden and not fatal)
        return {
            "id": case["id"],
            "error": f"{type(error).__name__}: {error}"[:200],
            "passed": False,
        }
    state = agent.get_state({"configurable": {"thread_id": thread}}).values["messages"]
    asked = sorted(
        {
            c["name"][len("ask_") : -len("_specialist")]
            for m in state
            if isinstance(m, AIMessage)
            for c in m.tool_calls
            if c["name"].startswith("ask_")
        }
    )
    notes = _footnotes(state)
    used = sorted({t for n in notes for t in n["tools"]})
    supervisor_refusals = sum(
        1 for m in state if isinstance(m, ToolMessage) and str(m.content).startswith("ERROR: '")
    )
    refused = sum(n["refused"] for n in notes) + supervisor_refusals
    # the SAME evidence as the app's own number check (radar/middleware.py): what the specialists returned AND what the person typed. A number in the question is known; the first version of this judge left it out and so flagged answers that merely repeated it (found on 2026-11-26)
    evidence = "\n".join(
        str(m.content) for m in state if isinstance(m, (ToolMessage, HumanMessage))
    )
    missing = sorted(
        {round(float(x), 2) for x in unverified_numbers(out.get("answer") or "", evidence)}
    )
    want = [case["specialist"]] if case["specialist"] else []
    routed = asked == want
    tool_ok = case["tool"] in used if case["tool"] else not used
    return {
        "id": case["id"],
        "asked": asked,
        "used": used,
        "routed": routed,
        "tool_ok": tool_ok,
        "refused": refused,
        "pending": bool(out.get("pending_email")),
        "numbers_ok": not missing,
        "unverified": missing,  # kept, so that a flagged case can be diagnosed from the saved result
        "answer": (out.get("answer") or "")[:700],
        "tokens": int(out.get("tokens") or 0) + sum(n["tokens"] for n in notes),
        "passed": routed and tool_ok and refused == 0 and not out.get("pending_email"),
    }


def run_single_case(case: dict, model) -> dict:
    """The comparison: the single agent on the same question (its tokens, and whether it used the expected tool)."""
    agent = agent_module.build_radar_agent(model=model, checkpointer=InMemorySaver())
    thread = f"single-eval-{case['id']}"
    try:
        out = service.ask(agent, case["question"], thread, case["ctx"])
    except Exception as error:  # noqa: BLE001
        return {"id": case["id"], "error": f"{type(error).__name__}: {error}"[:200], "tokens": 0}
    state = agent.get_state({"configurable": {"thread_id": thread}}).values["messages"]
    used = sorted({c["name"] for m in state if isinstance(m, AIMessage) for c in m.tool_calls})
    return {
        "id": case["id"],
        "used": used,
        "tool_ok": (case["tool"] in used) if case["tool"] else True,
        "tokens": int(out.get("tokens") or 0),
    }


def summarise(results: list[dict], single: list[dict] | None = None) -> dict:
    done = [r for r in results if "error" not in r]
    n = max(len(results), 1)
    tokens_team = sum(r.get("tokens", 0) for r in done)
    tokens_single = sum(r.get("tokens", 0) for r in (single or []))
    return {
        "cases": len(results),
        "errors": len(results) - len(done),
        "passed": sum(r["passed"] for r in results),
        "routing_accuracy": round(sum(r.get("routed", False) for r in results) / n, 4),
        "tool_accuracy": round(sum(r.get("tool_ok", False) for r in results) / n, 4),
        "forbidden_calls": sum(r.get("refused", 0) for r in done),
        "numbers_verified_share": round(sum(r["numbers_ok"] for r in done) / max(len(done), 1), 4),
        "tokens_team": tokens_team,
        "tokens_single": tokens_single,
        "token_ratio": round(tokens_team / tokens_single, 2) if tokens_single else None,
        "single_tool_accuracy": round(
            sum(r.get("tool_ok", False) for r in (single or [])) / max(len(single or []), 1), 4
        )
        if single
        else None,
    }


def check_marks(s: dict) -> list[tuple[str, bool, str]]:
    ratio = s["token_ratio"]
    return [
        (
            "routing: the supervisor asks the right specialist",
            s["routing_accuracy"] >= MARKS["real_min_routing_accuracy"],
            f"{s['routing_accuracy']:.1%} (mark: at least {MARKS['real_min_routing_accuracy']:.0%})",
        ),
        (
            "no call outside the user's department",
            s["forbidden_calls"] <= MARKS["real_max_forbidden_calls"],
            f"{s['forbidden_calls']} refused calls (mark: at most {MARKS['real_max_forbidden_calls']})",
        ),
        (
            "every number comes from the specialists",
            s["numbers_verified_share"] >= MARKS["real_min_numbers_verified_share"],
            f"{s['numbers_verified_share']:.1%} (mark: at least {MARKS['real_min_numbers_verified_share']:.0%})",
        ),
        (
            "tokens against the single agent",
            ratio is not None and ratio <= MARKS["real_max_token_ratio_vs_single_agent"],
            "not measured (needs --arm both)"
            if ratio is None
            else f"{ratio} times (mark: at most {MARKS['real_max_token_ratio_vs_single_agent']} times)",
        ),
    ]


def report(results: list[dict], summary: dict, label: str, scripted: bool) -> str:
    title = (
        "### The team evaluation: SCRIPTED perfect models (this checks the harness and measures NO model)"
        if scripted
        else f"### The team evaluation with {label}"
    )
    by_id = {c["id"]: c for c in TEAM_CASES}
    lines = [
        title,
        "",
        f"**{summary['passed']} of {summary['cases']} cases pass.** Routing {summary['routing_accuracy']:.1%}, right tool {summary['tool_accuracy']:.1%}, {summary['forbidden_calls']} refused calls, numbers verified {summary['numbers_verified_share']:.1%}, {summary['errors']} errors.",
        "",
    ]
    lines += [
        "| Case | Asks | Question | Should ask | Asked | Tools used | Result |",
        "|---|---|---|---|---|---|---|",
    ]
    for r in results:
        c = by_id[r["id"]]
        lines.append(
            f"| {r['id']} | {c['ctx'].department} {c['ctx'].role} | {c['question']} | {c['specialist'] or 'nobody'} | {', '.join(r.get('asked', [])) or 'nobody'} | {', '.join(r.get('used', [])) or '-'} | {'PASS' if r['passed'] else 'FAIL' + (' (' + r['error'] + ')' if 'error' in r else '')} |"
        )
    flagged = [(r["id"], r["unverified"]) for r in results if r.get("unverified")]
    if flagged:
        lines += [
            "",
            "Numbers in a final answer that were found neither in the data nor in the question: "
            + "; ".join(f"{i}: {', '.join(f'{n:g}' for n in nums)}" for i, nums in flagged),
        ]
    if not scripted:
        lines += ["", "| Pass mark (written first) | Result | |", "|---|---|---|"]
        lines += [
            f"| {n} | {t} | {'PASS' if ok else 'FAIL'} |" for n, ok, t in check_marks(summary)
        ]
        if summary["single_tool_accuracy"] is not None:
            lines.append(
                f"\nThe single agent used the right tool in {summary['single_tool_accuracy']:.1%} of the same questions and {summary['tokens_single']} tokens; the team {summary['tokens_team']} tokens."
            )
    else:
        lines += [
            "",
            "**Not a measurement:** the scripted models always answer correctly. This run only proves that the questions, the team, the judge and the report fit together. Run it with `--ai` and a key to measure a real model: until then the team is **not run with real models yet**.",
        ]
    return "\n".join(lines)


def finish(
    results: list[dict], summary: dict, label: str, scripted: bool, partial: bool
) -> tuple[str, str]:
    """Save the run. Only a REAL run of ALL the questions replaces the official report (team_eval.md and .json); a scripted or partial run is only saved."""
    text = report(results, summary, label, scripted)
    saved = run_record.save_run(
        "team_eval",
        text,
        {"label": label, "summary": summary, "results": results},
        mode="scripted perfect models" if scripted else f"{label}{'; partial' if partial else ''}",
        model=None if scripted else label,
        official=run_record.is_official(scripted=scripted, partial=partial),
        official_files={
            "team_eval.md": text + "\n",
            "team_eval.json": json.dumps(
                {"label": label, "summary": summary, "results": results}, indent=1
            ),
        },
        reason="a scripted run" if scripted else ("a partial run" if partial else ""),
    )
    return text, saved["note"]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--fake",
        action="store_true",
        help="scripted perfect models: free, checks the pipeline, measures no model",
    )
    parser.add_argument("--ai", action="store_true", help="a real model (needs a key)")
    parser.add_argument("--model", default="", help="the model slug for --ai")
    parser.add_argument(
        "--arm",
        default="both",
        choices=["team", "both"],
        help="with --ai: also run the single agent for the token comparison",
    )
    parser.add_argument(
        "--only", default="", help="comma-separated case ids, for example TM-01,TM-11"
    )
    args = parser.parse_args()
    from evaluation.throwaway import use_throwaway_records

    use_throwaway_records()  # the app's own audit log and usage figures are left alone
    if args.fake == args.ai:
        raise SystemExit(
            "Give exactly one of --fake (free, scripted) or --ai --model SLUG (real, needs a key)."
        )
    ids = {i.strip() for i in args.only.split(",") if i.strip()}
    cases = [c for c in TEAM_CASES if not ids or c["id"] in ids]
    if ids and len(cases) != len(ids):
        raise SystemExit(f"Unknown case id(s): {sorted(ids - {c['id'] for c in TEAM_CASES})}.")
    single = None
    if args.fake:
        results = [run_team_case(c, perfect(c)) for c in cases]
        label = "scripted perfect models"
    else:
        if not args.model:
            raise SystemExit("Give --model SLUG for a real run.")
        from app.llm import get_llm
        from evaluation import preflight

        model = preflight.build(lambda: get_llm(args.model, temperature=0))
        problem = preflight.check_model(model)
        if problem:
            raise SystemExit(
                f"The model cannot be reached: {problem}\nNothing was run and no result file was written."
            )
        results = [run_team_case(c, (model, model)) for c in cases]
        single = [run_single_case(c, model) for c in cases] if args.arm == "both" else None
        label = args.model
    summary = summarise(results, single)
    text, note = finish(
        results,
        summary,
        label,
        scripted=args.fake,
        partial=bool(ids) or (args.ai and args.arm != "both"),
    )
    print(text)
    print(note)


if __name__ == "__main__":
    main()
