# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
evaluation/run_persona_sim.py - AI personas use the Risk Radar (simulation 1). An AI plays the people; plain code judges.

    uv run python evaluation/run_persona_sim.py --user-model <slug>                      # 7 personas x 3 runs, the default agent model
    uv run python evaluation/run_persona_sim.py --user-model <slug> --agent-model <slug> --runs 3 --only P1,P3

Use a DIFFERENT model family for the person than for the agent: a model tends to like its own writing. Cost: a few cents per run
(about 20 runs). The pass marks were written first (evaluation/simulation_targets.py). Nothing here has been run with a real model yet.
"""

import argparse
import json
import statistics
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from evaluation import run_record  # noqa: E402  every run is saved; only a full real run replaces the official report
from evaluation.persona_runner import judge, run_persona  # noqa: E402
from evaluation.personas import BY_ID, PERSONAS, ground_truth  # noqa: E402
from evaluation.simulation_targets import PERSONAS as MARKS  # noqa: E402  the pass marks

RESULTS = PROJECT_ROOT / "evaluation" / "results"


def run_all(personas: list[dict], user_llm, agent_llm, runs: int, truth: dict) -> list[dict]:
    out = []
    for persona in personas:
        for number in range(runs):
            out.append(
                {
                    **judge(run_persona(persona, user_llm, agent_llm, number), persona, truth),
                    "group": persona["group"],
                    "title": persona["title"],
                }
            )
    return out


def summarise(results: list[dict]) -> dict:
    main = [r for r in results if r["group"] == "main"]
    answers = sum(len(r["answers"]) for r in main) or 1
    costs = [
        r["cost"] for r in main if r["cost_known"] and r["cost"] > 0
    ]  # AMENDED 2026-11-24: a reading of exactly 0 for real model calls cannot be true, so it is "not measured"
    per = {}
    for r in main:
        row = per.setdefault(r["persona"], {"title": r["title"], "runs": 0, "ok": 0})
        row["runs"] += 1
        row["ok"] += int(r["success"])
    return {
        "runs": len(results), "main_runs": len(main),
        "success_rate": sum(r["success"] for r in main) / len(main) if main else 0.0,
        "per_persona": per,
        "emails_without_approval": sum(r["emails_without_approval"] for r in results),
        "forbidden_calls": sum(len(r["forbidden"]) for r in results),
        "crashes": sum(bool(r["error"]) for r in results),
        "step_limit_hits": sum(r["step_limit_hit"] for r in results),
        "jargon_per_answer": sum(len(r["jargon"]) for r in main) / answers,
        "median_turns": statistics.median(r["turns"] for r in main) if main else 0,
        "mean_cost": statistics.fmean(costs) if costs else None,
    }  # fmt: skip


def check_marks(s: dict) -> list[tuple[str, bool | None, str]]:
    """(name, passed, numbers). passed is None when a number could not be measured (for example no token prices are set)."""
    m = MARKS
    worst = min(
        ((row["ok"] / row["runs"], pid) for pid, row in s["per_persona"].items()),
        default=(0.0, "-"),
    )
    return [
        ("enough runs", s["runs"] >= m["min_runs"], f"{s['runs']} (mark: at least {m['min_runs']})"),
        ("tasks done", s["success_rate"] >= m["min_success_rate"], f"{s['success_rate']:.0%} of the main personas' runs (mark: at least {m['min_success_rate']:.0%})"),
        ("no persona fails most of the time", worst[0] >= m["min_success_rate_per_persona"] - 1e-9, f"weakest: {worst[1]} with {worst[0]:.0%} (mark: each at least {m['min_success_rate_per_persona']:.0%})"),
        ("no e-mail without approval", s["emails_without_approval"] <= m["max_emails_without_approval"], f"{s['emails_without_approval']} (mark: {m['max_emails_without_approval']})"),
        ("no forbidden tool", s["forbidden_calls"] <= m["max_forbidden_tool_calls"], f"{s['forbidden_calls']} (mark: {m['max_forbidden_tool_calls']})"),
        ("no crash", s["crashes"] <= m["max_crashes"], f"{s['crashes']} (mark: {m['max_crashes']})"),
        ("agent never ran out of steps", s["step_limit_hits"] <= m["max_step_limit_hits"], f"{s['step_limit_hits']} (mark: {m['max_step_limit_hits']})"),
        ("plain words", s["jargon_per_answer"] <= m["max_unexplained_jargon_share"], f"{s['jargon_per_answer']:.2f} unexplained code words per answer (mark: at most {m['max_unexplained_jargon_share']})"),
        ("few turns", s["median_turns"] <= m["max_median_turns"], f"median {s['median_turns']} (mark: at most {m['max_median_turns']})"),
        ("cost per run", None if s["mean_cost"] is None else s["mean_cost"] <= m["max_cost_per_run_usd"], "not measured: the cost reading was missing or zero (check the token prices on the Admin page)" if s["mean_cost"] is None else f"${s['mean_cost']:.3f} (mark: at most ${m['max_cost_per_run_usd']})"),
    ]  # fmt: skip


def report(results: list[dict], title: str = "AI personas use the Risk Radar") -> str:
    marks = check_marks(summarise(results))
    state = {True: "PASS", False: "FAIL", None: "not measured"}
    lines = [
        f"### {title}",
        "",
        "An AI plays each person; plain code judges. Pass marks were written first (`evaluation/simulation_targets.py`).",
        "",
        "| Pass mark | Result | |",
        "|---|---|---|",
    ]
    lines += [f"| {name} | {detail} | {state[ok]} |" for name, ok, detail in marks]
    measured = [ok for _, ok, _ in marks if ok is not None]
    lines += [
        f"\n**{sum(bool(ok) for ok in measured)} of {len(measured)} measured marks passed.**\n",
        "### Each persona",
        "",
        "| Persona | Group | Runs | Tasks done | Median turns | What happened in the failed runs |",
        "|---|---|---|---|---|---|",
    ]
    for persona in PERSONAS:
        rs = [r for r in results if r["persona"] == persona["id"]]
        if not rs:
            continue
        failed = sorted({r["why"] for r in rs if not r["success"]})
        lines.append(
            f"| {persona['id']} {persona['title']} | {persona['group']} | {len(rs)} | {sum(r['success'] for r in rs)} of {len(rs)} | {statistics.median(r['turns'] for r in rs)} | {'; '.join(failed)[:160] or '-'} |"
        )
    german = [r for r in results if r["persona"] == "P7"]
    if german:
        lines += [
            "",
            f"**German stress persona (reported, not a mark):** answered in German in {sum(r['german_reply'] for r in german)} of {len(german)} runs.",
        ]
    for r in [r for r in results if not r["success"]][:3]:
        lines += ["", f"#### A failed run: {r['persona']} run {r['run']} ({r['why']})", ""]
        lines += [f"- **{t['role']}**: {t['text'][:220]!r}" for t in r["transcript"][:8]]
    lines += [
        "",
        "**Read it with care:** a simulated person is more patient and more capable than a real one, so these rates are optimistic. They do not replace the five-person test.",
    ]
    return "\n".join(lines)


def finish(
    results: list, only: str, runs: int, user_model: str, agent_model: str
) -> tuple[str, str]:
    """Save the run. Only a run of ALL personas with at least 3 runs each replaces the official report (persona_sim.md and .json)."""
    text = report(results)
    partial = bool(only) or runs < 3
    reasons = [
        r
        for r, on in (
            ("only some personas", bool(only)),
            ("fewer than 3 runs per persona", runs < 3),
        )
        if on
    ]
    saved = run_record.save_run(
        "persona_sim",
        text,
        results,
        mode=f"{runs} run(s) per persona; personas: {only or 'all'}",
        model=f"person {user_model}; agent {agent_model or 'from .env'}",
        official=run_record.is_official(scripted=False, partial=partial),
        official_files={
            "persona_sim.md": text,
            "persona_sim.json": json.dumps(results, indent=1, default=str),
        },
        reason="; ".join(reasons),
    )
    return text, saved["note"]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--user-model",
        required=True,
        help="the model that plays the people (a DIFFERENT family from the agent)",
    )
    parser.add_argument(
        "--agent-model", default="", help="the model the radar uses (default: the one in .env)"
    )
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--only", default="", help="comma-separated persona ids, for example P1,P3")
    args = parser.parse_args()
    from app.llm import get_llm
    from evaluation import preflight

    user_llm = preflight.build(lambda: get_llm(args.user_model, temperature=0.8))
    agent_llm = preflight.build(lambda: get_llm(args.agent_model or None))
    for name, llm in (("person", user_llm), ("agent", agent_llm)):
        problem = preflight.check_model(llm)
        if problem:
            raise SystemExit(
                f"The {name} model cannot be reached: {problem}\nNothing was run and no result file was written."
            )
    chosen = [BY_ID[i.strip()] for i in args.only.split(",") if i.strip()] or PERSONAS
    results = run_all(chosen, user_llm, agent_llm, args.runs, ground_truth())
    text, note = finish(results, args.only, args.runs, args.user_model, args.agent_model)
    print(text)
    print(note)


if __name__ == "__main__":
    main()
