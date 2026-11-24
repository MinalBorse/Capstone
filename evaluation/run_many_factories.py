# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
evaluation/run_many_factories.py - the radar on MANY random made-up factories (simulation 2: code only, no AI, free).

    uv run python evaluation/run_many_factories.py                 # 20 factories, seeds 1001 to 1020 (about 30 s each)
    uv run python evaluation/run_many_factories.py --n 30
    uv run python evaluation/run_many_factories.py --report-only   # rebuild the report from the saved results

WHY: the held-out result ("4 of 5 incidents found, cause accuracy 75%") is ONE factory. Was that typical, or luck?
Each factory here has the same five incidents planted at random places and dates (evaluation/random_factories.py). The rules are
frozen: they were tuned on the dev factory only, so every factory is as unseen as the held-out one.

The pass marks are in evaluation/simulation_targets.py (written before the first run). Every factory is saved as soon as it is
done (evaluation/results/many_factories.json), so a long run can be stopped and continued.
"""

import argparse
import json
import statistics
import sys
import tempfile
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from datasets.ebike import generate  # noqa: E402  the factory simulator
from evaluation.random_factories import describe, random_plan  # noqa: E402
from evaluation.run_radar_backtest import evaluate_paths  # noqa: E402  the same scoring as the real backtest
from evaluation.simulation_targets import MANY_FACTORIES as MARKS  # noqa: E402  the pass marks

RESULTS = PROJECT_ROOT / "evaluation" / "results"
SAVED = RESULTS / "many_factories.json"
FIRST_SEED = 1001


def run_factory(seed: int) -> dict:
    """Make one random factory, run the radar over it, and keep the numbers that matter."""
    started = time.perf_counter()
    plan = random_plan(seed)
    with tempfile.TemporaryDirectory() as folder:
        folder = Path(folder)
        db_path = generate.write_dataset(f"rand{seed}", seed, folder, folder, plan=plan)
        result = evaluate_paths(db_path, folder / f"answer_key_rand{seed}.csv")
    return {
        "seed": seed,
        "plan": describe(plan),
        "found": result["incidents_detected"],
        "of": result["incidents_total"],
        "incidents": [
            {"type": i["type"], "detected": i["detected"], "days": i["days_to_detect"]}
            for i in result["incidents"]
        ],
        "alerts": result["alerts_total"],
        "precision": result["precision"],
        "false_alarms": result["false_alarms"],
        "clean_window_alarms": result["false_alarms_in_clean_window"],
        "cause_accuracy": result["cause_accuracy"],
        "cause_checked": result["cause_checked"],
        "seconds": round(time.perf_counter() - started, 1),
    }


def diagnose(seeds: list[int]) -> str:
    """Re-run some factories and show which true causes the graph confuses with which answers (a confusion table)."""
    confusions, per_factory = {}, []
    for seed in seeds:
        plan = random_plan(seed)
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            db_path = generate.write_dataset(f"rand{seed}", seed, folder, folder, plan=plan)
            result = evaluate_paths(db_path, folder / f"answer_key_rand{seed}.csv")
        per_factory.append((seed, result["cause_accuracy"], result["cause_checked"]))
        for d in result["cause_details"]:
            row = confusions.setdefault((d["incident"], d["want"]), {"total": 0, "right": 0, "answers": {}})
            row["total"] += 1
            row["right"] += int(d["got"] == d["want"])
            if d["got"] != d["want"]:
                row["answers"][str(d["got"])] = row["answers"].get(str(d["got"]), 0) + 1
    lines = [
        f"### Which causes the graph confuses (re-run of {len(seeds)} weak factories: " + ", ".join(f"{s} ({a:.0%} of {n})" for s, a, n in per_factory) + ")",
        "",
        "| Incident that really happened | True cause label | Alerts | Right | The graph's wrong answers |",
        "|---|---|---|---|---|",
    ]
    for (incident, want), row in sorted(confusions.items(), key=lambda kv: kv[1]["right"] / kv[1]["total"]):
        wrong = ", ".join(f"{a} x{n}" for a, n in sorted(row["answers"].items(), key=lambda kv: -kv[1])) or "none"
        lines.append(f"| {incident} | {want} | {row['total']} | {row['right']} ({row['right'] / row['total']:.0%}) | {wrong} |")
    return "\n".join(lines)


def load_saved() -> list[dict]:
    return json.loads(SAVED.read_text(encoding="utf-8")) if SAVED.exists() else []


def percentile(values: list[float], share: float) -> float:
    """A simple percentile (nearest rank), enough for a report of 20 to 50 numbers."""
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, max(0, round(share * (len(ordered) - 1))))]


def spread(values: list[float]) -> dict:
    return {
        "min": min(values),
        "p10": percentile(values, 0.10),
        "median": statistics.median(values),
        "p90": percentile(values, 0.90),
        "max": max(values),
        "mean": statistics.fmean(values),
    }


def summarise(results: list[dict]) -> dict:
    """Everything the marks and the report need, from the list of factories."""
    n = len(results)
    all_incidents = [i for r in results for i in r["incidents"]]
    types = {}
    for incident in all_incidents:
        row = types.setdefault(incident["type"], {"planted": 0, "found": 0, "days": []})
        row["planted"] += 1
        row["found"] += int(incident["detected"])
        if incident["days"] is not None:
            row["days"].append(incident["days"])
    return {
        "factories": n,
        "share_4_of_5": sum(r["found"] >= 4 for r in results) / n,
        "share_5_of_5": sum(r["found"] == r["of"] for r in results) / n,
        "overall_recall": sum(i["detected"] for i in all_incidents) / len(all_incidents),
        "share_precise": sum(r["precision"] >= MARKS["precision_mark"] for r in results) / n,
        "share_clean_alarm": sum(r["clean_window_alarms"] > 0 for r in results) / n,
        "share_causal": sum(r["cause_accuracy"] >= MARKS["cause_mark"] for r in results) / n,
        "mean_cause_accuracy": statistics.fmean(r["cause_accuracy"] for r in results),
        "found_spread": spread([r["found"] for r in results]),
        "precision_spread": spread([r["precision"] for r in results]),
        "cause_spread": spread([r["cause_accuracy"] for r in results]),
        "types": types,
    }


def check_marks(summary: dict) -> list[tuple[str, bool, str]]:
    """Every pass mark of simulation 2: (name, passed, the numbers)."""
    s, m = summary, MARKS
    return [
        ("enough factories", s["factories"] >= m["min_factories"], f"{s['factories']} (mark: at least {m['min_factories']})"),
        ("at least 4 of 5 found in most factories", s["share_4_of_5"] >= m["min_share_with_4_of_5"], f"{s['share_4_of_5']:.0%} of factories (mark: at least {m['min_share_with_4_of_5']:.0%})"),
        ("overall recall", s["overall_recall"] >= m["min_overall_recall"], f"{s['overall_recall']:.0%} of all planted incidents (mark: at least {m['min_overall_recall']:.0%})"),
        ("precise in most factories", s["share_precise"] >= m["min_share_precise"], f"{s['share_precise']:.0%} of factories had precision of at least {m['precision_mark']:.0%} (mark: at least {m['min_share_precise']:.0%})"),
        ("quiet clean window", s["share_clean_alarm"] <= m["max_share_with_clean_window_alarm"], f"{s['share_clean_alarm']:.0%} of factories had a false alarm there (mark: at most {m['max_share_with_clean_window_alarm']:.0%})"),
        ("cause right in most factories", s["share_causal"] >= m["min_share_causal"], f"{s['share_causal']:.0%} of factories reached {m['cause_mark']:.0%} (mark: at least {m['min_share_causal']:.0%})"),
        ("cause right on average", s["mean_cause_accuracy"] >= m["min_mean_cause_accuracy"], f"{s['mean_cause_accuracy']:.0%} (mark: at least {m['min_mean_cause_accuracy']:.0%})"),
    ]  # fmt: skip


def report(results: list[dict]) -> str:
    """The markdown report: the marks first, then the spread, then what failed and where."""
    s = summarise(results)
    marks = check_marks(s)
    lines = [
        f"### The radar on {s['factories']} random factories (seeds {min(r['seed'] for r in results)} to {max(r['seed'] for r in results)})",
        "",
        "Each factory has the same five incidents planted at random vendors, materials and dates. The rules are frozen (tuned on the dev factory only). "
        "Pass marks were written before the first run (`evaluation/simulation_targets.py`).",
        "",
        "| Pass mark | Result | |",
        "|---|---|---|",
    ]
    lines += [f"| {name} | {detail} | {'PASS' if ok else 'FAIL'} |" for name, ok, detail in marks]
    lines += [f"\n**{sum(ok for _, ok, _ in marks)} of {len(marks)} marks passed.**\n", "### How much factories differ", "", "| | Min | 10th percentile | Median | 90th percentile | Max | Mean |", "|---|---|---|---|---|---|---|"]
    for label, key, fmt in (("Incidents found (of 5)", "found_spread", "{:.0f}"), ("Precision", "precision_spread", "{:.0%}"), ("Cause accuracy", "cause_spread", "{:.0%}")):
        row = s[key]
        lines.append(f"| {label} | " + " | ".join(fmt.format(row[k]) for k in ("min", "p10", "median", "p90", "max", "mean")) + " |")
    lines += ["", "### Which incident types are missed, and how long they take to find", "", "| Incident type | Planted | Found | Median days to detect |", "|---|---|---|---|"]
    for name, row in sorted(s["types"].items(), key=lambda kv: kv[1]["found"] / kv[1]["planted"]):
        days = f"{statistics.median(row['days']):.0f}" if row["days"] else "none found"
        lines.append(f"| {name} | {row['planted']} | {row['found']} ({row['found'] / row['planted']:.0%}) | {days} |")
    worst = sorted(results, key=lambda r: (r["found"], r["cause_accuracy"]))[:5]
    lines += ["", "### The five weakest factories (re-run one with `generate.write_dataset(..., plan=random_plan(seed))`)", "", "| Seed | Found | Precision | Cause accuracy | Clean-window alarms | Plan |", "|---|---|---|---|---|---|"]
    for r in worst:
        lines.append(f"| {r['seed']} | {r['found']}/{r['of']} | {r['precision']:.0%} | {r['cause_accuracy']:.0%} | {r['clean_window_alarms']} | {r['plan']} |")
    lines += ["", f"Total run time {sum(r['seconds'] for r in results) / 60:.1f} minutes ({statistics.fmean(r['seconds'] for r in results):.0f} seconds per factory on this computer).", "",
              "**Read it with care:** the factories are made by the same generator the rules were built for, so this shows how the rules behave when incidents move around, not how they behave on a real factory."]  # fmt: skip
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--n", type=int, default=20, help="how many factories (default 20)")
    parser.add_argument("--first-seed", type=int, default=FIRST_SEED)
    parser.add_argument("--diagnose", default="", help="comma-separated seeds to re-run and explain (which causes are confused)")
    parser.add_argument("--report-only", action="store_true", help="do not run anything, rebuild the report from the saved results")
    args = parser.parse_args()
    RESULTS.mkdir(parents=True, exist_ok=True)
    if args.diagnose:
        text = diagnose([int(x) for x in args.diagnose.split(",")])
        (RESULTS / "many_factories_diagnosis.md").write_text(text, encoding="utf-8")
        print(text)
        return
    saved = load_saved()
    if not args.report_only:
        wanted = range(args.first_seed, args.first_seed + args.n)
        done = {r["seed"] for r in saved}
        for seed in wanted:
            if seed in done:
                continue
            result = run_factory(seed)
            saved.append(result)
            SAVED.write_text(json.dumps(saved, indent=1), encoding="utf-8")  # saved after EVERY factory
            print(f"seed {seed}: found {result['found']}/{result['of']}, precision {result['precision']:.0%}, cause {result['cause_accuracy']:.0%} ({result['seconds']} s)", flush=True)
    chosen = [r for r in saved if args.first_seed <= r["seed"] < args.first_seed + args.n] if not args.report_only else saved
    if not chosen:
        raise SystemExit("No results yet. Run without --report-only first.")
    text = report(chosen)
    (RESULTS / "many_factories.md").write_text(text, encoding="utf-8")
    print("\n" + text)


if __name__ == "__main__":
    main()
