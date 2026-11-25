# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
evaluation/run_logistics_eval.py - do the three logistics rules find the planted logistics incidents? (code only, no AI, free)

    uv run python evaluation/run_logistics_eval.py --sets tuning     (the tuning factories only: a partial run, saved but it replaces nothing)
    uv run python evaluation/run_logistics_eval.py                   (tuning AND confirmation: the full run, which replaces the official report)

THE FACTORIES. Each is the practice plan (five incidents) PLUS the three logistics incidents of datasets/ebike/generate.py: I7 one customer's orders are held, I8 one carrier takes 3 days
longer, I9 one carrier charges 30% more per unit, with a random customer, random carriers and random dates (seeds 3001-3008 tuning, 4001-4012 confirmation). They are built here, in a folder of their own.
THE REPLAY. Every day from 2025-10-15 to 2026-09-30 the three rules run, with the same cooldown as the other alerts (radar/simulator.py).
A HIT is an alert of the right type for the right entity whose first day lies between the start and the end of the incident's window. A FALSE ALARM is an alert of one of these three
types that no logistics incident explains. The marks are LOGISTICS in evaluation/simulation_targets.py (written first, the settings of the rules fixed there) and are judged on the CONFIRMATION factories.
"""

import argparse
import json
import os
import random
import statistics
import sys
import tempfile
import time
from datetime import date
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from datasets.ebike import generate  # noqa: E402  the factory
from evaluation import run_record  # noqa: E402  every run is saved; only a full run replaces the official report
from evaluation.random_factories import random_plan  # noqa: E402  the five practice incidents, valid by the rules there
from evaluation.simulation_targets import LOGISTICS as MARKS  # noqa: E402  the pass marks, written first
from radar import db, detectors, logistics_alerts, simulator  # noqa: E402

CACHE = Path(os.getenv("LOGISTICS_LAB_DIR", str(Path(tempfile.gettempdir()) / "logistics_lab")))
REPLAY_START, REPLAY_END = "2025-10-15", "2026-09-30"
KINDS = {
    "CUSTOMER_HOLD": "BACKLOG_AGE",
    "CARRIER_DELAY": "CARRIER_DELAY",
    "FREIGHT_JUMP": "FREIGHT_COST_JUMP",
}


def logistics_plan(seed: int) -> dict:
    """The five practice incidents plus I7 (a held customer), I8 (a slower carrier) and I9 (a dearer carrier), all at random."""
    plan = random_plan(seed)
    rng = random.Random(seed * 7 + 1)
    carriers = list(generate.CARRIERS)
    slow = rng.choice(carriers)
    dear = rng.choice([c for c in carriers if c != slow])
    start7 = rng.randint(150, 300)
    start8, start9 = rng.randint(120, 330), rng.randint(120, 330)
    plan["I7"] = {
        "customer": f"C{rng.randint(1, 20):03d}",
        "from_day": start7,
        "to_day": start7 + 25,
        "release_day": start7 + 40,
    }
    plan["I8"] = {"carrier": slow, "from_day": start8, "to_day": start8 + 45, "extra_days": 3}
    plan["I9"] = {"carrier": dear, "from_day": start9, "to_day": start9 + 45, "factor": 1.30}
    return plan


def build(seed: int) -> Path:
    """Make one logistics factory (kept in the cache folder) and return the folder."""
    folder = CACHE / f"seed{seed}"
    if not (folder / f"ebike_log{seed}.duckdb").exists():
        generate.write_dataset(f"log{seed}", seed, folder, folder, plan=logistics_plan(seed))
    return folder


def replay_factory(seed: int) -> dict:
    folder = build(seed)
    tables = detectors.prepare(db.load_tables(folder / f"ebike_log{seed}.duckdb"))
    key = [
        r
        for r in simulator.load_answer_key(folder / f"answer_key_log{seed}.csv")
        if r["incident_type"] in KINDS
    ]
    history, raised, seconds = {}, [], []
    for day in pd.date_range(REPLAY_START, REPLAY_END):
        clock = time.time()
        found = logistics_alerts.run_logistics_detectors(tables, day)
        seconds.append(time.time() - clock)
        raised.extend(simulator.apply_cooldown(found, history, day.date()))
    hits, explained = [], set()
    for row in key:
        start, end = date.fromisoformat(row["start_date"]), date.fromisoformat(row["window_end"])
        direct = [
            a
            for a in raised
            if a.alert_type == KINDS[row["incident_type"]]
            and a.entity == row["entities"]
            and start <= date.fromisoformat(a.first_detected) <= end
        ]
        explained.update(a.alert_id for a in direct)
        first = min((date.fromisoformat(a.first_detected) for a in direct), default=None)
        hits.append(
            {
                "kind": row["incident_type"],
                "hit": bool(direct),
                "days": None if first is None else (first - start).days,
            }
        )
    return {
        "seed": seed,
        "incidents": hits,
        "false_alarms": sum(1 for a in raised if a.alert_id not in explained),
        "alerts": len(raised),
        "seconds_max": max(seconds),
    }


def evaluate(seeds: list[int]) -> dict:
    rows = [replay_factory(s) for s in seeds]
    incidents = [i for r in rows for i in r["incidents"]]
    kinds = {k: [i for i in incidents if i["kind"] == k] for k in KINDS}
    days = [i["days"] for i in incidents if i["hit"]]
    return {
        "seeds": seeds,
        "incidents": len(incidents),
        "recall": round(sum(i["hit"] for i in incidents) / len(incidents), 4),
        "recall_by_kind": {
            k: [round(sum(i["hit"] for i in v) / len(v), 3), len(v)] for k, v in kinds.items()
        },
        "false_alarms_per_factory": round(sum(r["false_alarms"] for r in rows) / len(rows), 3),
        "alerts_per_factory": round(sum(r["alerts"] for r in rows) / len(rows), 2),
        "median_days_to_detect": statistics.median(days) if days else None,
        "seconds_max": round(max(r["seconds_max"] for r in rows), 3),
        "misses": [
            {"seed": r["seed"], "kind": i["kind"]}
            for r in rows
            for i in r["incidents"]
            if not i["hit"]
        ][:12],
    }


def check_marks(r: dict) -> list[tuple[str, bool, str]]:
    each = {k: v[0] for k, v in r["recall_by_kind"].items()}
    return [
        (
            "recall over all planted logistics incidents",
            r["recall"] >= MARKS["min_recall"],
            f"{r['recall']:.1%} (mark: at least {MARKS['min_recall']:.0%})",
        ),
        (
            "recall of each of the three kinds",
            min(each.values()) >= MARKS["min_recall_each"],
            ", ".join(f"{k} {v:.0%}" for k, v in each.items())
            + f" (mark: each at least {MARKS['min_recall_each']:.0%})",
        ),
        (
            "false alarms per factory",
            r["false_alarms_per_factory"] <= MARKS["max_false_alarms_per_factory"],
            f"{r['false_alarms_per_factory']} (mark: at most {MARKS['max_false_alarms_per_factory']})",
        ),
        (
            "median days from the start to the first alert",
            r["median_days_to_detect"] is not None
            and r["median_days_to_detect"] <= MARKS["max_median_days_to_detect"],
            f"{r['median_days_to_detect']} days (mark: at most {MARKS['max_median_days_to_detect']})",
        ),
        (
            "speed: the three rules for one day",
            r["seconds_max"] <= MARKS["max_seconds_per_day"],
            f"slowest {r['seconds_max']} s (mark: at most {MARKS['max_seconds_per_day']} s)",
        ),
    ]


def table(r: dict, title: str) -> list[str]:
    lines = [
        f"### {title} ({len(r['seeds'])} factories, {r['incidents']} planted logistics incidents)",
        "",
        "| Incident | Found | How many |",
        "|---|---|---|",
    ]
    lines += [f"| {k} | {v[0]:.0%} | {v[1]} |" for k, v in r["recall_by_kind"].items()]
    lines += [
        "",
        f"Recall {r['recall']:.1%}; {r['false_alarms_per_factory']} false alarms and {r['alerts_per_factory']} alerts per factory; median {r['median_days_to_detect']} days to the first alert.",
    ]
    return lines


def report(results: dict) -> str:
    lines = []
    if "tuning" in results:
        lines += table(results["tuning"], "Tuning factories") + [""]
    if "confirm" in results:
        lines += table(results["confirm"], "Confirmation factories, judged once") + [
            "",
            "| Pass mark (written first) | Result | |",
            "|---|---|---|",
        ]
        checks = check_marks(results["confirm"])
        lines += [f"| {n} | {t} | {'PASS' if ok else 'FAIL'} |" for n, ok, t in checks]
        lines.append(f"\n**{sum(ok for _, ok, _ in checks)} of {len(checks)} marks passed.**")
    lines += [
        "",
        "**Read it with care:** the factories are simulated and the incidents are planted with clean windows; real carriers and customers are messier. A rule that fires says where to look, not why.",
    ]
    return "\n".join(lines)


def finish(results: dict, full: bool) -> tuple[str, str]:
    """Save the run. Only the full run (tuning and confirmation factories) replaces the official report (logistics_eval.md and .json)."""
    text = report(results)
    saved = run_record.save_run(
        "logistics_eval",
        text,
        results,
        mode="full" if full else f"partial: {', '.join(results)} only",
        model=None,
        official=run_record.is_official(scripted=False, partial=not full),
        official_files={
            "logistics_eval.md": text + "\n",
            "logistics_eval.json": json.dumps(results, indent=1),
        },
        reason="" if full else "a partial run",
    )
    return text, saved["note"]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--sets", default="both", choices=["tuning", "confirm", "both"])
    args = parser.parse_args()
    results = {}
    if args.sets in ("tuning", "both"):
        results["tuning"] = evaluate(
            list(range(MARKS["tuning_seeds"][0], MARKS["tuning_seeds"][1] + 1))
        )
    if args.sets in ("confirm", "both"):
        results["confirm"] = evaluate(
            list(range(MARKS["confirm_seeds"][0], MARKS["confirm_seeds"][1] + 1))
        )
    text, note = finish(results, full=args.sets == "both")
    print(text)
    print(note)


if __name__ == "__main__":
    main()
