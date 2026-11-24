# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
evaluation/run_radar_backtest.py - measure the Risk Radar against the answer keys.

RUN IT (from the project root):
    uv run python datasets/ebike/generate.py        # once, to create the data
    uv run python evaluation/run_radar_backtest.py  # about one minute, no AI cost

WHAT IT DOES
    For each dataset ("dev" and "heldout"):
      1. replay the year day by day with the five rules       (radar/simulator.py)
      2. score the alerts against the answer key              (recall, precision, false alarms, days to detect)
      3. run the investigation graph on every explained alert (does it name the true cause?)
      4. compare with the targets in radar_targets.py         (PASS or FAIL)
      5. write evaluation/results/radar_<dataset>.json and .md

IT COSTS NOTHING: no AI model is called. Everything here is plain code.
"""

import json  # to save the results
import sys  # to fix the import path
from pathlib import Path  # file paths

PROJECT_ROOT = Path(__file__).resolve().parent.parent  # the project root
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))  # so "import radar" works when run as a script

from evaluation.radar_targets import DEV_TARGETS, HELDOUT_TARGETS  # noqa: E402  the pass marks
from radar import db, detectors, simulator  # noqa: E402  the rules and the scorer
from radar import investigation_graph as graph_module  # noqa: E402  the cause finder
from radar.config import DATA_DIR  # noqa: E402

REPLAY_START, REPLAY_END = "2025-10-01", "2026-09-30"  # the first 3 months are the clean window
RESULTS_DIR = PROJECT_ROOT / "evaluation" / "results"  # where results are saved


def evaluate(dataset: str) -> dict:
    """Run the whole evaluation for one dataset and return the numbers."""
    return evaluate_paths(
        DATA_DIR / f"ebike_{dataset}.duckdb",
        PROJECT_ROOT / "datasets" / "ebike" / f"answer_key_{dataset}.csv",
    )


def evaluate_paths(db_path, key_path) -> dict:
    """The same evaluation for any factory file and its answer key (the random factories use this)."""
    tables = db.load_tables(db_path)  # load the factory data
    key_rows = simulator.load_answer_key(key_path)
    alerts = simulator.replay(tables, REPLAY_START, REPLAY_END)  # the time-lapse
    result = simulator.score(alerts, key_rows)  # recall, precision, false alarms ...
    prepared = detectors.prepare(tables)  # clean tables for the graph
    graph = graph_module.build_investigation_graph(prepared)  # build the cause finder once
    correct, total, uncertain = 0, 0, 0  # counters for the cause accuracy
    details = []  # one line per explained alert: what was true and what the graph answered
    for alert in alerts:  # every alert
        incident = simulator.explaining_incident(alert, key_rows)  # which incident explains it?
        if incident is None:
            continue  # unexplained alerts have no "true cause" to compare with
        run = graph_module.investigate(graph, alert.model_dump())  # run the graph
        want = graph_module.CAUSE_OF_INCIDENT[incident["incident_type"]]  # the true cause
        got = run["ranking"][0]["cause"] if run["ranking"] else None  # the graph's top cause
        total += 1
        correct += int(got == want)
        details.append(
            {"incident": incident["incident_type"], "alert_type": alert.alert_type, "want": want, "got": got}
        )
        uncertain += int(run["verdict"] == "human_review")  # the graph asked for a person
    result["cause_accuracy"] = correct / total if total else 0.0
    result["cause_checked"] = total
    result["cause_details"] = details
    result["cause_sent_to_human"] = uncertain
    return result


def check_targets(result: dict, targets: dict) -> list[tuple[str, bool, str]]:
    """Compare the result with the targets. Returns (name, passed, text) for each."""
    return [
        (
            "Incidents detected",
            result["incidents_detected"] >= targets["min_incidents_detected"],
            f"{result['incidents_detected']} of {result['incidents_total']} (target at least {targets['min_incidents_detected']})",
        ),
        (
            "Precision",
            result["precision"] >= targets["min_precision"],
            f"{result['precision']:.0%} (target at least {targets['min_precision']:.0%})",
        ),
        (
            "False alarms in the clean window",
            result["false_alarms_in_clean_window"] <= targets["max_false_alarms_in_clean_window"],
            f"{result['false_alarms_in_clean_window']} (target at most {targets['max_false_alarms_in_clean_window']})",
        ),
        (
            "Cause accuracy",
            result["cause_accuracy"] >= targets["min_cause_accuracy"],
            f"{result['cause_accuracy']:.0%} of {result['cause_checked']} (target at least {targets['min_cause_accuracy']:.0%})",
        ),
    ]


def main() -> None:
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)  # make sure the folder exists
    for dataset, targets in (("dev", DEV_TARGETS), ("heldout", HELDOUT_TARGETS)):
        result = evaluate(dataset)  # all the numbers
        checks = check_targets(result, targets)  # PASS / FAIL per target
        text = simulator.report_as_markdown(dataset, result)  # the report
        text += (
            f"\n\n- Cause accuracy of the investigation graph: **{result['cause_accuracy']:.0%}** "
            f"({result['cause_checked']} explained alerts, {result['cause_sent_to_human']} sent to a human)\n\n"
        )
        text += "| Target | Result | Pass? |\n|---|---|---|\n"
        text += "\n".join(
            f"| {name} | {detail} | {'PASS' if ok else 'FAIL'} |" for name, ok, detail in checks
        )
        (RESULTS_DIR / f"radar_{dataset}.md").write_text(
            text + "\n", encoding="utf-8"
        )  # the readable report
        (RESULTS_DIR / f"radar_{dataset}.json").write_text(
            json.dumps(result, indent=2), encoding="utf-8"
        )  # the raw numbers
        print(text, "\n")


if __name__ == "__main__":
    main()
