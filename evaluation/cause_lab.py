# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
evaluation/cause_lab.py - a workbench for the CAUSE FINDER (radar/investigation_graph.py). Code only, no AI, free.

WHY: replaying one random factory takes about half a minute, which is too slow for trying ideas. The lab replays each factory ONCE, keeps its
data and the alerts that a planted incident explains, and then scores any version of the cause finder on them in seconds.

    uv run python evaluation/cause_lab.py build 1001-1010 --budget 270      (resumable: it skips factories already built)
    uv run python evaluation/cause_lab.py score 1001-1010 --label baseline  (writes evaluation/results/cause_lab_<label>.json)
    uv run python evaluation/cause_lab.py compare baseline after_change     (a table of the two, per cause)

The factories are kept in the folder named by CAUSE_LAB_DIR (default: a temporary folder). Tune on one set of seeds, confirm ONCE on another.

TWO SCORINGS: strict (the official one: the first incident that explains an alert) and ANY (right if the answer is the cause of ANY incident that explains
it). 4% of alerts are explained by two incidents, and the demand surge looked weak (77%) only under the strict one.
"""

import argparse
import importlib
import json
import os
import sys
import tempfile
import time
from collections import Counter
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from datasets.ebike import generate  # noqa: E402
from evaluation.random_factories import random_plan  # noqa: E402
from evaluation.run_radar_backtest import REPLAY_END, REPLAY_START  # noqa: E402
from radar import db, detectors, simulator  # noqa: E402

CACHE = Path(os.getenv("CAUSE_LAB_DIR", str(Path(tempfile.gettempdir()) / "cause_lab")))
RESULTS = ROOT / "evaluation" / "results"
CAUSES = ["vendor_slowdown", "master_data_error", "bad_batch", "price_increase", "demand_surge"]


def parse_seeds(text: str) -> list[int]:
    """'1001-1003' is 1001, 1002, 1003; '7' is 7; '1,5,9' is three seeds."""
    seeds = []
    for part in text.split(","):
        if "-" in part:
            first, last = part.split("-")
            seeds += list(range(int(first), int(last) + 1))
        else:
            seeds.append(int(part))
    return seeds


def folder_of(seed: int) -> Path:
    return CACHE / f"seed{seed}"


def build(seed: int) -> bool:
    """Make one random factory, replay it, and keep the alerts that an incident explains. Returns False if it was already built."""
    folder = folder_of(seed)
    if (folder / "explained.json").exists():
        return False
    folder.mkdir(parents=True, exist_ok=True)
    db_path = generate.write_dataset(f"rand{seed}", seed, folder, folder, plan=random_plan(seed))
    tables = db.load_tables(db_path)
    key_rows = simulator.load_answer_key(folder / f"answer_key_rand{seed}.csv")
    explained = []
    for alert in simulator.replay(tables, REPLAY_START, REPLAY_END):
        incident = simulator.explaining_incident(alert, key_rows)
        if incident is not None:
            explained.append(
                {"alert": alert.model_dump(mode="json"), "incident": incident["incident_type"]}
            )
    (folder / "explained.json").write_text(json.dumps(explained), encoding="utf-8")
    return True


def build_many(seeds: list[int], budget_seconds: float) -> tuple[int, int]:
    """Build the factories that are missing until the time budget is used up. Returns (built now, still missing)."""
    started, built = time.time(), 0
    for seed in seeds:
        if (folder_of(seed) / "explained.json").exists():
            continue
        if time.time() - started > budget_seconds:
            break
        built += int(build(seed))
    missing = [s for s in seeds if not (folder_of(s) / "explained.json").exists()]
    return built, len(missing)


def explaining_all(alert: dict, key_rows: list[dict]) -> list[str]:
    """EVERY planted incident that explains this alert, directly or downstream. The official scorer (radar/simulator.py) returns only the FIRST
    one, so an alert that two incidents explain (a stock alert on a material with a master data error DURING a demand surge) is marked right
    for one cause only. Same rules as the official scorer, but it keeps going."""
    day = date.fromisoformat(str(alert["first_detected"])[:10])
    found = []
    for row in key_rows:
        tokens = set(row["entities"].split(";"))
        start = date.fromisoformat(row["start_date"])
        direct = (
            alert["alert_type"] == row["expected_alert_type"]
            and set(alert["entity"].split("|")) <= tokens
            and start <= day <= date.fromisoformat(row["window_end"])
        )
        downstream = (
            bool(row["effect_alert_type"])
            and alert["alert_type"] == row["effect_alert_type"]
            and alert["entity"] in row["effect_entities"].split(";")
            and day >= start
        )
        if direct or downstream:
            found.append(row["incident_type"])
    return found


def score(seeds: list[int], module_name: str = "radar.investigation_graph") -> dict:
    """Run the CURRENT version of the cause finder on every cached alert. Two scorings: STRICT (the official one: the first incident that
    explains the alert) and ANY (right if the answer is the cause of ANY incident that explains the alert)."""
    module = importlib.reload(importlib.import_module(module_name))
    per_cause = {
        c: {"total": 0, "right": 0, "right_any": 0, "confident_wrong": 0, "answers": Counter()}
        for c in CAUSES
    }
    misses, per_seed = [], []
    human = total = right_any = ambiguous = 0
    for seed in seeds:
        folder = folder_of(seed)
        explained = json.loads((folder / "explained.json").read_text(encoding="utf-8"))
        key_rows = simulator.load_answer_key(next(folder.glob("answer_key_*.csv")))
        graph = module.build_investigation_graph(
            detectors.prepare(db.load_tables(next(folder.glob("*.duckdb"))))
        )
        seed_right = seed_total = 0
        for item in explained:
            run = module.investigate(graph, item["alert"])
            want = module.CAUSE_OF_INCIDENT[item["incident"]]
            ranking = run["ranking"]
            got = ranking[0]["cause"] if ranking else None
            acceptable = {
                module.CAUSE_OF_INCIDENT[i] for i in explaining_all(item["alert"], key_rows)
            } or {want}
            row = per_cause[want]
            row["total"] += 1
            row["right"] += int(got == want)
            row["right_any"] += int(got in acceptable)
            right_any += int(got in acceptable)
            ambiguous += int(len(acceptable) > 1)
            total += 1
            seed_total += 1
            seed_right += int(got == want)
            human += int(run["verdict"] == "human_review")
            if got != want:
                row["answers"][str(got)] += 1
                row["confident_wrong"] += int(
                    run["verdict"] == "report"
                )  # claimed a cause with confidence and was wrong (a human review is not a claim)
                misses.append(
                    {
                        "seed": seed,
                        "want": want,
                        "got": got,
                        "acceptable": sorted(acceptable),
                        "top": [(f["cause"], f["confidence"]) for f in ranking[:3]],
                        "alert_type": item["alert"]["alert_type"],
                        "first_detected": item["alert"]["first_detected"],
                    }
                )
        per_seed.append({"seed": seed, "alerts": seed_total, "right": seed_right})
    right = sum(r["right"] for r in per_cause.values())
    return {
        "per_seed": per_seed, "seeds": seeds, "alerts": total, "right": right, "accuracy": right / total if total else 0.0,
        "right_any": right_any, "accuracy_any": right_any / total if total else 0.0, "ambiguous_alerts": ambiguous,
        "sent_to_human": human, "confident_wrong": sum(r["confident_wrong"] for r in per_cause.values()),
        "per_cause": {c: {"total": r["total"], "right": r["right"], "right_any": r["right_any"], "confident_wrong": r["confident_wrong"], "answers": dict(r["answers"])} for c, r in per_cause.items()},
        "misses": misses,
    }  # fmt: skip


def rate(row: dict) -> float | None:
    return row["right"] / row["total"] if row["total"] else None


def table(result: dict) -> str:
    lines = [
        f"Seeds {result['seeds'][0]}-{result['seeds'][-1]}: {result['right']} of {result['alerts']} alerts named right ({result['accuracy']:.0%}); {result.get('confident_wrong', '?')} CONFIDENT wrong answers; {result['sent_to_human']} sent to a human.",
        "",
        "| True cause | Alerts | Right | Wrong answers (top of the ranking) |",
        "|---|---|---|---|",
    ]
    for cause, row in result["per_cause"].items():
        if row["total"]:
            wrong = (
                ", ".join(
                    f"{a} x{n}" for a, n in sorted(row["answers"].items(), key=lambda kv: -kv[1])
                )
                or "none"
            )
            lines.append(
                f"| {cause} | {row['total']} | {row['right']} ({row['right'] / row['total']:.0%}) | {wrong} |"
            )
    if "right_any" in result:
        lines.append(
            f"\nCounting an answer as right if ANY incident that explains the alert has that cause: {result['right_any']} of {result['alerts']} ({result['accuracy_any']:.0%}); {result['ambiguous_alerts']} alerts are explained by more than one cause."
        )
        for cause, row in result["per_cause"].items():
            if row["total"] and row.get("right_any") is not None:
                lines.append(
                    f"- {cause}: strict {row['right']} of {row['total']} ({row['right'] / row['total']:.0%}), any explaining cause {row['right_any']} of {row['total']} ({row['right_any'] / row['total']:.0%})"
                )
    share, mean = factory_view(result)
    lines.append(
        f"\nPer factory: {share:.0%} of the factories have at least 90% of their causes right (old mark: 60%); the mean per factory is {mean:.0%} (old mark: 85%)."
    )
    return "\n".join(lines)


def factory_view(result: dict) -> tuple[float, float]:
    """The OLD many-factories marks, on these factories: the share of factories whose cause accuracy is at least 90%, and the mean per factory."""
    accuracies = [f["right"] / f["alerts"] for f in result["per_seed"] if f["alerts"]]
    return sum(a >= 0.9 for a in accuracies) / len(accuracies), sum(accuracies) / len(accuracies)


def _format(row: dict) -> str:
    return (
        f"{row['right']} of {row['total']} ({row['right'] / row['total']:.0%})"
        if row["total"]
        else "-"
    )


def compare(before: dict, after: dict) -> str:
    lines = ["| True cause | Alerts | Before | After |", "|---|---|---|---|"]
    for cause in CAUSES:
        b, a = before["per_cause"][cause], after["per_cause"][cause]
        if b["total"] or a["total"]:
            lines.append(f"| {cause} | {a['total']} | {_format(b)} | {_format(a)} |")
    lines.append(
        f"| **all** | {after['alerts']} | {before['right']} of {before['alerts']} ({before['accuracy']:.0%}) | {after['right']} of {after['alerts']} ({after['accuracy']:.0%}) |"
    )
    return "\n".join(lines)


def load_result(label: str) -> dict:
    return json.loads((RESULTS / f"cause_lab_{label}.json").read_text(encoding="utf-8"))


def main() -> None:
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    b = sub.add_parser("build")
    b.add_argument("seeds")
    b.add_argument("--budget", type=float, default=270)
    s = sub.add_parser("score")
    s.add_argument("seeds")
    s.add_argument("--label", default="now")
    c = sub.add_parser("compare")
    c.add_argument("before")
    c.add_argument("after")
    args = parser.parse_args()
    RESULTS.mkdir(parents=True, exist_ok=True)
    if args.command == "build":
        built, missing = build_many(parse_seeds(args.seeds), args.budget)
        print(
            f"built {built} factories now; {missing} still missing (run the same command again to continue)"
        )
    elif args.command == "score":
        result = score(parse_seeds(args.seeds))
        (RESULTS / f"cause_lab_{args.label}.json").write_text(
            json.dumps(result, indent=1), encoding="utf-8"
        )
        print(table(result))
    else:
        print(compare(load_result(args.before), load_result(args.after)))


if __name__ == "__main__":
    main()
