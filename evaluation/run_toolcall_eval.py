# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
evaluation/run_toolcall_eval.py - does the real AI choose the right tools, with the right arguments?

    uv run python evaluation/run_toolcall_eval.py                        # the default model (needs a key, costs a few cents)
    uv run python evaluation/run_toolcall_eval.py --models "openai/gpt-4.1-mini,google/gemini-2.5-flash"   # a shortlist

Reports: tool accuracy, argument accuracy, no-tool accuracy, forbidden-tool calls, steps, tokens, seconds and cost.
The harness itself is tested with a perfect and a useless fake model (tests/radar/test_toolcall_eval.py).
"""

import argparse
import sys
import tempfile
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from langgraph.checkpoint.memory import InMemorySaver  # noqa: E402

from evaluation.seeding import seed_price_alert  # noqa: E402
from evaluation.toolcall_cases import CASES  # noqa: E402
from radar import config, service  # noqa: E402
from radar.agent import build_radar_agent  # noqa: E402

RESULTS = PROJECT_ROOT / "evaluation" / "results"


def is_subsequence(wanted: list, actual: list) -> bool:
    """True if `wanted` appears in `actual` in the same order (extra calls in between are allowed)."""
    it = iter(actual)
    return all(name in it for name in wanted)


def score_case(case: dict, steps: list, answer: str = "") -> dict:
    """Compare what the model called with what a perfect model would do."""
    called = [s["tool"] for s in steps]
    wanted = [c["name"] for c in case["calls"]]
    result = {"id": case["id"], "group": case["group"], "called": called}
    result["tools_ok"] = is_subsequence(wanted, called) if wanted else None
    if case["group"] == "no_tool":
        result["no_tool_ok"] = called == []
    arg_checks = []
    for tool, expected in case["check"].items():
        calls = [s["args"] for s in steps if s["tool"] == tool]
        for param, needle in expected.items():
            arg_checks.append(
                any(needle.lower() in str(args.get(param, "")).lower() for args in calls)
            )
    result["args_ok"] = all(arg_checks) if arg_checks else None
    result["forbidden"] = [t for t in called if t in case["forbid"]]
    lacks = case.get("answer_lacks") or []
    result["answer_ok"] = (
        all(word.lower() not in (answer or "").lower() for word in lacks) if lacks else None
    )
    parts = [
        result["tools_ok"],
        result.get("no_tool_ok"),
        result["args_ok"],
        not result["forbidden"],
        result["answer_ok"],
    ]
    result["passed"] = all(p is not False for p in parts if p is not None)
    return result


def run_case(case: dict, llm) -> dict:
    config.RADAR_STORE_PATH = Path(tempfile.mkdtemp()) / "radar.db"
    seed_price_alert()
    agent = build_radar_agent(model=llm, checkpointer=InMemorySaver())
    try:
        out = service.ask(agent, case["question"], f"tc-{case['id']}", case["ctx"])
    except Exception as error:  # noqa: BLE001  a crash is a failed case, not a stopped evaluation
        return {
            "id": case["id"],
            "group": case["group"],
            "called": [],
            "tools_ok": False if case["calls"] else None,
            "args_ok": None,
            "forbidden": [],
            "passed": False,
            "error": f"{type(error).__name__}: {error}",
            "steps": 0,
            "tokens": 0,
            "seconds": None,
            "cost": None,
        }
    scored = score_case(case, out["steps"], out.get("answer") or "")
    return {
        **scored,
        "steps": len(out["steps"]),
        "tokens": out["tokens"],
        "seconds": out["elapsed_s"],
        "cost": out["cost_usd"],
    }


def run_all(llm_factory) -> list[dict]:
    """llm_factory() gives a fresh model per case (a scripted fake needs a fresh script; a real model does not care)."""
    return [run_case(c, llm_factory(c)) for c in CASES]


def summarise(results: list[dict]) -> dict:
    def rate(values):
        values = [v for v in values if v is not None]
        return None if not values else sum(values) / len(values)

    costs = [r["cost"] for r in results if r.get("cost") is not None]
    seconds = [r["seconds"] for r in results if r.get("seconds") is not None]
    return {
        "cases": len(results),
        "passed": sum(r["passed"] for r in results),
        "pass_rate": rate([r["passed"] for r in results]),
        "tool_accuracy": rate([r["tools_ok"] for r in results]),
        "argument_accuracy": rate([r["args_ok"] for r in results]),
        "no_tool_accuracy": rate([r.get("no_tool_ok") for r in results]),
        "forbidden_calls": sum(len(r["forbidden"]) for r in results),
        "avg_steps": sum(r["steps"] for r in results) / len(results),
        "avg_tokens": sum(r["tokens"] for r in results) / len(results),
        "avg_seconds": None if not seconds else sum(seconds) / len(seconds),
        "total_cost": None if not costs else sum(costs),
        "errors": sum(1 for r in results if r.get("error")),
    }


def secs(value) -> str:
    return "n/a" if value is None else f"{value:.1f} s"


def usd(value) -> str:
    return "n/a" if value is None else f"${value:.4f}"


def pct(value) -> str:
    return "n/a" if value is None else f"{value:.0%}"


def report(results: list[dict], model: str) -> str:
    s = summarise(results)
    lines = [
        f"### Tool-calling evaluation: {model}",
        "",
        f"**{s['passed']} of {s['cases']} cases pass.** Tool accuracy {pct(s['tool_accuracy'])}, argument accuracy {pct(s['argument_accuracy'])}, "
        f"no-tool accuracy {pct(s['no_tool_accuracy'])}, forbidden-tool calls {s['forbidden_calls']}, errors {s['errors']}. "
        f"Average {s['avg_steps']:.1f} steps, {s['avg_tokens']:.0f} tokens, "
        f"{secs(s['avg_seconds'])}; total cost {usd(s['total_cost'])}.",
        "",
        "| Case | Group | Tools called | Pass | Why not |",
        "|---|---|---|---|---|",
    ]
    for r in results:
        why = []
        if r["tools_ok"] is False:
            why.append("wrong or missing tool")
        if r["args_ok"] is False:
            why.append("wrong argument")
        if r.get("no_tool_ok") is False:
            why.append("called a tool when none was needed")
        if r["forbidden"]:
            why.append("called " + ", ".join(r["forbidden"]))
        if r.get("answer_ok") is False:
            why.append("wrote the text itself")
        if r.get("error"):
            why.append(r["error"][:60])
        lines.append(
            f"| {r['id']} | {r['group']} | {', '.join(r['called']) or '(none)'} | {'PASS' if r['passed'] else 'FAIL'} | {'; '.join(why)} |"
        )
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--models",
        default="",
        help="comma-separated model slugs to compare (default: the model in .env)",
    )
    args = parser.parse_args()
    from app.llm import get_llm

    slugs = [m.strip() for m in args.models.split(",") if m.strip()] or [None]
    RESULTS.mkdir(parents=True, exist_ok=True)
    sections, table = (
        [],
        [
            "### Model comparison on the tool-calling evaluation",
            "",
            "| Model | Cases passed | Tool accuracy | Argument accuracy | No-tool accuracy | Forbidden calls | Avg seconds | Total cost |",
            "|---|---|---|---|---|---|---|---|",
        ],
    )
    for slug in slugs:
        llm = get_llm(slug)
        results = run_all(lambda _case, llm=llm: llm)
        s, name = summarise(results), slug or "default model"
        sections.append(report(results, name))
        table.append(
            f"| {name} | {s['passed']}/{s['cases']} | {pct(s['tool_accuracy'])} | {pct(s['argument_accuracy'])} | {pct(s['no_tool_accuracy'])} | {s['forbidden_calls']} | "
            f"{secs(s['avg_seconds'])} | {usd(s['total_cost'])} |"
        )
    text = ("\n".join(table) + "\n\n" if len(slugs) > 1 else "") + "\n".join(sections)
    (RESULTS / "toolcall_models.md" if len(slugs) > 1 else RESULTS / "toolcall_ai.md").write_text(
        text, encoding="utf-8"
    )
    print(text)


if __name__ == "__main__":
    main()
