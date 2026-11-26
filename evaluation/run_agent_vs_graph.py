# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
evaluation/run_agent_vs_graph.py - does a plain agent find the cause as well as the free investigation graph? (Sprint 3: single agent versus graph)

THE TWO ARMS, on the SAME alerts
    graph  the investigation graph: plain code, three specialists, no AI, no cost (radar/investigation_graph.py)
    agent  an agent with SQL, alert details and the glossary, but WITHOUT the investigation tool. It must end with 'CAUSE: <label>'.
Both choose from the same five labels and are scored the same way as the backtest: is the label the true cause of the planted incident?

HOW TO RUN
    uv run python evaluation/run_agent_vs_graph.py --graph-only                         free, no AI: the graph arm alone
    uv run python evaluation/run_agent_vs_graph.py --datasets dev,heldout --max-alerts 12   the real comparison (a few cents to a dollar)
    uv run python evaluation/run_agent_vs_graph.py --local --model qwen2.5-7b-instruct       with a model on this computer
    uv run python evaluation/run_agent_vs_graph.py --datasets dev --max-alerts 6 --max-steps 30   a second condition: does a larger step limit change the agent's result?

The hypotheses were written before any run (evaluation/experiment_targets.py). NOTHING here has been run with a real model yet.
Result: evaluation/results/agent_vs_graph.md (with --max-steps N: agent_vs_graph_stepsN.md, so the registered comparison is never overwritten by the second condition).
"""

import argparse
import os
import random
import re
import sys
import tempfile
from contextlib import contextmanager
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from langgraph.checkpoint.memory import InMemorySaver  # noqa: E402

from evaluation.experiment_targets import AGENT_VS_GRAPH  # noqa: E402
from evaluation.preflight import build, check_model  # noqa: E402
from radar import config, db, detectors, service, simulator, store  # noqa: E402
from radar import investigation_graph as graph_module  # noqa: E402
from radar import middleware as middleware_module  # noqa: E402
from radar.agent import build_radar_agent  # noqa: E402
from radar.config import DATA_DIR  # noqa: E402
from radar.context import RadarContext  # noqa: E402
from radar.prompts import get_radar_prompt  # noqa: E402
from radar.tools import RADAR_TOOLS  # noqa: E402

RESULTS = PROJECT_ROOT / "evaluation" / "results"
LABELS = tuple(
    graph_module.CAUSE_OF_INCIDENT.values()
)  # vendor_slowdown, bad_batch, demand_surge, price_increase, master_data_error
PLAIN_TOOLS = [
    tool for tool in RADAR_TOOLS if tool.name != "investigate_alert"
]  # the agent may NOT use the graph
EVALUATOR = RadarContext("agent-eval", "Evaluator", "admin", "All")
QUESTION = (
    "Alert {alert_id} was raised. What is the most likely cause? Investigate with your tools, then end your answer with one last line "
    "exactly like 'CAUSE: <label>' where <label> is one of: {labels}."
)
REPLAY_START, REPLAY_END = "2025-10-01", "2026-09-30"


def parse_label(answer: str | None) -> str | None:
    """The label on the LAST 'CAUSE: ...' line, or None when there is none or it is not one of the five labels."""
    found = re.findall(r"CAUSE:\s*([a-z_]+)", answer or "", flags=re.IGNORECASE)
    label = found[-1].lower() if found else None
    return label if label in LABELS else None


def build_cases(dataset: str, max_alerts: int | None = None, seed: int = 0) -> list[dict]:
    """Every alert that a planted incident explains, with the true cause and the graph's answer. Takes about 20 seconds per dataset."""
    tables = db.load_tables(DATA_DIR / f"ebike_{dataset}.duckdb")
    key_rows = simulator.load_answer_key(
        PROJECT_ROOT / "datasets" / "ebike" / f"answer_key_{dataset}.csv"
    )
    alerts = simulator.replay(tables, REPLAY_START, REPLAY_END)
    graph = graph_module.build_investigation_graph(detectors.prepare(tables))
    cases = []
    for alert in alerts:
        incident = simulator.explaining_incident(alert, key_rows)
        if incident is None or incident["incident_type"] not in graph_module.CAUSE_OF_INCIDENT:
            continue
        run = graph_module.investigate(graph, alert.model_dump())
        truth = graph_module.CAUSE_OF_INCIDENT[incident["incident_type"]]
        got = run["ranking"][0]["cause"] if run["ranking"] else None
        cases.append(
            {
                "dataset": dataset,
                "alert": alert,
                "incident": incident["incident_id"],
                "truth": truth,
                "graph": got,
                "graph_correct": got == truth,
            }
        )
    if max_alerts and len(cases) > max_alerts:
        cases = sorted(
            random.Random(seed).sample(cases, max_alerts), key=lambda c: c["alert"].alert_id
        )  # a seeded sample: the same one every time
    return cases


INVESTIGATE_LINE = "- To find the cause of an alert, use investigate_alert. It runs three specialists in parallel.\n"
PLAIN_LINE = (
    "- To find the cause of an alert, read its details and check the data with your tools.\n"
)


def plain_prompt(ctx) -> str:
    """The app's instructions for the agent arm. AMENDED 2026-11-26: the app's own instructions tell the agent to use investigate_alert, a tool this arm is not given
    (several of the agent's answers said 'the investigation tool is not available'), so the line is replaced here, in the experiment only. The real app is untouched."""
    return get_radar_prompt(ctx).replace(INVESTIGATE_LINE, PLAIN_LINE)


@contextmanager
def plain_instructions():
    original = middleware_module.get_radar_prompt
    middleware_module.get_radar_prompt = plain_prompt
    try:
        yield
    finally:
        middleware_module.get_radar_prompt = original


@contextmanager
def dataset_database(dataset: str | None):
    """The agent's tools read config.EBIKE_DB_PATH (the dev data unless the app is told otherwise). AMENDED 2026-11-26: the comparison built the heldout alerts from
    ebike_heldout.duckdb but never pointed the agent at it, so for every heldout alert the agent was shown ANOTHER factory's data (found when its answers said the alert's stock
    was far below the stock snapshot of the same date). Every alert is now investigated on the database of its own dataset; the real app is untouched."""
    original = config.EBIKE_DB_PATH
    if dataset:
        config.EBIKE_DB_PATH = DATA_DIR / f"ebike_{dataset}.duckdb"
    try:
        yield
    finally:
        config.EBIKE_DB_PATH = original


def check_instructions() -> None:
    """Stop before any money is spent if the app's instructions no longer contain the line that this experiment replaces."""
    if INVESTIGATE_LINE not in get_radar_prompt(EVALUATOR):
        raise SystemExit(
            "The app's instructions changed: the line about investigate_alert was not found, so the amendment in plain_prompt must be looked at first."
        )


def ask_agent(case: dict, llm) -> dict:
    """Ask the plain agent about one alert. A crash is a wrong answer, not a stopped experiment."""
    config.RADAR_STORE_PATH = Path(tempfile.mkdtemp()) / "radar.db"  # its own empty store
    store.save_alerts([case["alert"]])
    agent = build_radar_agent(model=llm, checkpointer=InMemorySaver(), tools=PLAIN_TOOLS)
    question = QUESTION.format(alert_id=case["alert"].alert_id, labels=", ".join(LABELS))
    try:
        with dataset_database(case.get("dataset")), plain_instructions():
            out = service.ask(agent, question, f"avg-{case['alert'].alert_id}", EVALUATOR)
    except Exception as error:  # noqa: BLE001
        return {
            "agent": None,
            "agent_correct": False,
            "label_missing": True,
            "error": f"{type(error).__name__}: {error}",
            "answer": "",
            "stopped_by_limit": False,
            "steps": 0,
            "tokens": 0,
            "seconds": None,
            "cost": None,
        }
    label = parse_label(out["answer"])
    return {
        "agent": label,
        "agent_correct": label == case["truth"],
        "label_missing": label is None,
        "error": None,
        "answer": (out["answer"] or "")[
            :600
        ],  # kept, so that a wrong or missing label can be looked at
        "stopped_by_limit": (out["answer"] or "").startswith(
            service.STEP_LIMIT_MESSAGE.split(".")[0]
        ),  # cut off by the step limit before it could answer
        "steps": len(out["steps"]),
        "tokens": out["tokens"],
        "seconds": out["elapsed_s"],
        "cost": out["cost_usd"],
        "used_graph_tool": any(step["tool"] == "investigate_alert" for step in out["steps"]),
    }


def run_agent_arm(cases: list[dict], llm_factory) -> list[dict]:
    """llm_factory(case) gives the model (a stand-in needs a fresh script per case)."""
    return [{**case, **ask_agent(case, llm_factory(case))} for case in cases]


def summarise(rows: list[dict], with_agent: bool) -> dict:
    """The numbers of one dataset."""
    n = len(rows)
    out = {"alerts": n, "graph_accuracy": sum(r["graph_correct"] for r in rows) / n if n else None}
    if with_agent and n:
        costs = [r["cost"] for r in rows if r.get("cost") is not None]
        seconds = [r["seconds"] for r in rows if r.get("seconds") is not None]
        out |= {
            "agent_accuracy": sum(r["agent_correct"] for r in rows) / n,
            "agreement": sum(r["agent"] == r["graph"] for r in rows) / n,
            "label_miss_rate": sum(r["label_missing"] for r in rows) / n,
            "avg_steps": sum(r["steps"] for r in rows) / n,
            "avg_tokens": sum(r["tokens"] for r in rows) / n,
            "avg_seconds": sum(seconds) / len(seconds) if seconds else None,
            "cost_per_alert": sum(costs) / n if costs else None,
            "used_graph_tool": sum(bool(r.get("used_graph_tool")) for r in rows),
            "step_limit_stops": sum(bool(r.get("stopped_by_limit")) for r in rows),
        }
    return out


def judge(summaries: dict, targets: dict = AGENT_VS_GRAPH) -> dict:
    """The three pre-registered hypotheses, judged on every dataset that has an agent arm."""
    verdicts = {"H1_accuracy": [], "H2_cost": [], "H3_format": []}
    for dataset, s in summaries.items():
        if "agent_accuracy" not in s:
            continue
        gap = (s["graph_accuracy"] - s["agent_accuracy"]) * 100
        verdicts["H1_accuracy"].append(
            (
                dataset,
                gap <= targets["max_accuracy_gap_points"],
                f"gap {gap:+.0f} points (limit {targets['max_accuracy_gap_points']:.0f})",
            )
        )
        cost = s["cost_per_alert"]
        verdicts["H2_cost"].append(
            (
                dataset,
                None if cost is None else cost > 0,
                "cost unknown" if cost is None else f"agent ${cost:.4f} per alert, graph $0",
            )
        )
        verdicts["H3_format"].append(
            (
                dataset,
                s["label_miss_rate"] <= targets["max_label_misses"],
                f"{s['label_miss_rate']:.0%} of answers lacked a valid label (limit {targets['max_label_misses']:.0%})",
            )
        )
    return verdicts


def report(
    summaries: dict,
    verdicts: dict,
    with_agent: bool,
    model: str = "",
    rows: list | None = None,
    step_limit: int | None = None,
) -> str:
    pct = lambda x: "n/a" if x is None else f"{x:.0%}"  # noqa: E731
    lines = [
        "# Single agent versus investigation graph",
        "",
        f"Model of the agent arm: {model or 'none (graph only)'}. Hypotheses were written before the first run: `evaluation/experiment_targets.py`.",
        "",
    ]
    if with_agent:
        lines += [
            "Agent instructions: the app's own, except that the line telling the agent to use the investigation tool is replaced (amended 2026-11-26: that tool is not offered in this comparison). Data: every alert is investigated on the database of its own dataset (amended 2026-11-26: before that the agent arm read the dev database for every dataset, so heldout agent numbers from before the amendment are void).",
            "",
        ]
    if with_agent:
        lines += [
            "| Dataset | Alerts | Graph accuracy | Agent accuracy | Agent agrees with graph | Answers without a valid label | Avg steps | Avg tokens | Avg seconds | Agent cost per alert |",
            "|---|---|---|---|---|---|---|---|---|---|",
        ]
        for d, s in summaries.items():
            seconds = "n/a" if s["avg_seconds"] is None else f"{s['avg_seconds']:.1f} s"
            cost = "n/a" if s["cost_per_alert"] is None else f"${s['cost_per_alert']:.4f}"
            lines.append(
                f"| {d} | {s['alerts']} | {pct(s['graph_accuracy'])} | {pct(s['agent_accuracy'])} | {pct(s['agreement'])} | {pct(s['label_miss_rate'])} | {s['avg_steps']:.1f} | {s['avg_tokens']:.0f} | {seconds} | {cost} |"
            )
        lines += ["", "## Hypotheses", ""]
        for key, items in verdicts.items():
            for dataset, ok, note in items:
                lines.append(
                    f"- {key} on {dataset}: **{'unknown' if ok is None else 'PASS' if ok else 'FAIL'}** ({note})"
                )
        used = sum(s.get("used_graph_tool", 0) for s in summaries.values())
        lines += [
            "",
            f"The agent arm was not offered the investigation tool (tool calls to it, which must be 0: {used}).",
        ]
        cut = sum(s.get("step_limit_stops", 0) for s in summaries.values())
        total = sum(s["alerts"] for s in summaries.values())
        limit_text = str(step_limit) if step_limit else "the app's own"
        lines += [
            "",
            f"**The agent was cut off by the step limit in {cut} of {total} alerts** (the limit was {limit_text} steps; a cut-off answer has no label).",
        ]
        if rows:
            lines += [
                "",
                "## Alert by alert",
                "",
                "| Dataset | Alert | True cause | Graph said | Agent said | Steps | Cut off by the step limit |",
                "|---|---|---|---|---|---|---|",
            ]
            lines += [
                f"| {r.get('dataset', '-')} | {r['alert'].alert_id} | {r['truth']} | {r['graph']} | {r['agent'] or '(no valid label)'} | {r['steps']} | {'yes' if r.get('stopped_by_limit') else 'no'} |"
                for r in rows
            ]
            lines += ["", "## What the agent answered (the first 300 characters)", ""]
            lines += [
                f"- {r.get('dataset', '-')} {r['alert'].alert_id}: {(r.get('answer') or r.get('error') or '(nothing)')[:300].replace(chr(10), ' ')}"
                for r in rows
            ]
    else:
        lines += ["| Dataset | Explained alerts | Graph accuracy |", "|---|---|---|"]
        lines += [
            f"| {d} | {s['alerts']} | {pct(s['graph_accuracy'])} |" for d, s in summaries.items()
        ]
        lines += [
            "",
            "Graph arm only: no AI was used. Run without --graph-only to compare it with an agent.",
        ]
    lines += [
        "",
        "Limits: one model, a small sample, a single run of each alert. A language model is not repeatable, so a gap of a few points is noise.",
        "",
    ]
    return "\n".join(lines)


def apply_step_limit(limit: int) -> int:
    """Set the step limit of the agent arm (0 keeps the app's own) and return the limit in force. The registered comparison uses the app's own limit; a larger one is a second condition."""
    if limit:
        service.MAX_AGENT_STEPS = limit
    return service.MAX_AGENT_STEPS


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--datasets", default="dev,heldout")
    parser.add_argument(
        "--max-alerts",
        type=int,
        default=12,
        help="alerts per dataset for the agent arm (the graph arm uses the same ones)",
    )
    parser.add_argument("--graph-only", action="store_true", help="run only the free graph arm")
    parser.add_argument(
        "--model", default="", help="the REAL model name (default: the model in .env)"
    )
    parser.add_argument("--local", action="store_true")
    parser.add_argument(
        "--max-steps",
        type=int,
        default=0,
        help="the agent's step limit (default: the app's own); a larger one is a second condition and writes its own file",
    )
    args = parser.parse_args()
    if args.local:
        os.environ["LLM_PROVIDER"] = "local"
        if args.model:
            os.environ["LOCAL_MODEL"] = args.model
    step_limit = apply_step_limit(args.max_steps)
    if not args.graph_only:
        check_instructions()
    summaries, verdict_rows = {}, []
    llm = None
    if not args.graph_only:
        from app.llm import get_llm

        llm = build(lambda: get_llm(None if args.local else (args.model or None)))
        problem = check_model(llm)  # one trivial question BEFORE the real runs
        if problem:
            raise SystemExit(
                f"The model could not answer a test question: {problem}\nNothing was run and no result file was written."
            )
    for dataset in [d.strip() for d in args.datasets.split(",") if d.strip()]:
        cases = build_cases(dataset, None if args.graph_only else args.max_alerts)
        rows = cases if args.graph_only else run_agent_arm(cases, lambda _case: llm)
        summaries[dataset] = summarise(rows, not args.graph_only)
        verdict_rows += [{**row, "dataset": dataset} for row in rows]
    text = report(
        summaries,
        {} if args.graph_only else judge(summaries),
        not args.graph_only,
        "" if args.graph_only else (args.model or "the model in .env"),
        None if args.graph_only else verdict_rows,
        None if args.graph_only else step_limit,
    )
    RESULTS.mkdir(parents=True, exist_ok=True)
    (
        RESULTS
        / (f"agent_vs_graph_steps{args.max_steps}.md" if args.max_steps else "agent_vs_graph.md")
    ).write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
