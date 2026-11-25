# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
evaluation/run_briefing_eval.py - is the daily briefing consistent, private and fast? (code only, no AI, free)

    uv run python evaluation/run_briefing_eval.py                       (all 25 cached factories, two days each: the full run, which replaces the official report)
    uv run python evaluation/run_briefing_eval.py --seeds 1001-1003     (a partial run: saved in evaluation/results/runs/, replaces nothing)

JUDGED, for every factory on two days and for the three departments:
  1. CONSISTENCY. Every number in the briefing (and its line of text) equals the number the source module gives when called directly (overdue orders, the vendors to look at first,
     bad batches, orders short of material, stocks likely to run low, customers to inform, stocks to raise).
  2. WHO SEES WHAT. A Purchasing or Production briefing holds no customer id, no customer name and no word about cost; a Logistics briefing holds no vendor score and no batch.
  3. SPEED. A briefing builds in at most 3 seconds (95th percentile; the department 'All' is timed on a few samples).
The pass marks are BRIEFING in evaluation/simulation_targets.py (written first).
NOT JUDGED: whether the briefing is what a person needs this morning (no one has used it), and the modules themselves (each has its own evaluation).
"""

import argparse
import json
import re
import sys
import time
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from evaluation import cause_lab as lab  # noqa: E402  (the cached random factories)
from evaluation import run_record  # noqa: E402  every run is saved; only a full run replaces the official report
from evaluation.simulation_targets import BRIEFING as MARKS  # noqa: E402  the pass marks, written first
from radar import (  # noqa: E402  the modules the briefing repeats
    briefing,
    db,
    detectors,
    inventory,
    notice,
    purchasing,
    quality,
    readiness,
    runout,
    vendor_risk,
)

DEFAULT_SEEDS = "1001-1010,2001-2015"
DAYS = ("2026-03-01", "2026-06-15")


def direct_values(tables: dict, as_of: pd.Timestamp, department: str) -> dict:
    """The number of every item of a department, worked out by calling the source modules directly (not through radar/briefing.py)."""
    out = {}
    if department == "Purchasing":
        out["overdue"] = len(purchasing.find_overdue(tables, as_of))
        out["vendors"] = len(vendor_risk.rank_vendors(tables, as_of)[:3])
        out["batches"] = len(quality.suspects(tables, as_of))
    elif department == "Production":
        out["readiness"] = sum(1 for r in readiness.look_ahead(tables, as_of) if r["short"])
        out["batches"] = len(quality.suspects(tables, as_of))
    else:
        rows = runout.runout_rows(tables, as_of)
        out["runout"] = sum(
            1 for r in rows if r["status"] in ("below safety now", "urgent", "watch")
        )
        out["notices"] = len(notice.customers_to_inform(tables, notice.watch_orders(tables, as_of)))
        out["inventory"] = sum(
            1 for r in inventory.stock_advice(tables, as_of) if r["advice"] == "raise"
        )
    return out


def leaks(text: str, department: str, tables: dict) -> list[str]:
    """What a department's briefing must never hold."""
    found = []
    if department in ("Purchasing", "Production"):
        words = set(re.findall(r"[A-Za-z0-9]+", text))
        found += sorted(words & set(tables["customers"]["customer_id"]))
        found += [n for n in tables["customers"]["customer_name"] if n and n in text]
        found += [w for w in ("cost", "Cost") if w in text]
    if department == "Logistics":
        found += [w for w in ("score", "Batch", "batch", "Vendors to look") if w in text]
    return found


def evaluate(seeds: list[int]) -> dict:
    cases = consistent = leaked = 0
    seconds, problems = [], []
    for seed in seeds:
        folder = lab.folder_of(seed)
        tables = detectors.prepare(db.load_tables(next(folder.glob("*.duckdb"))))
        for day in DAYS:
            as_of = pd.Timestamp(day)
            for department in ("Purchasing", "Production", "Logistics"):
                started = time.time()
                items = briefing.build(tables, as_of, department)
                seconds.append(time.time() - started)
                text = briefing.briefing_as_text(items, as_of, department)
                want = direct_values(tables, as_of, department)
                got = {i["key"]: i["value"] for i in items}
                lines = {i["key"]: f"- {i['label']}: {i['value']}." for i in items}
                ok = got == want and all(line in text for line in lines.values())
                bad = leaks(text, department, tables)
                cases += 1
                consistent += ok
                leaked += len(bad)
                if not ok or bad:
                    problems.append(
                        {
                            "seed": seed,
                            "as_of": day,
                            "department": department,
                            "got": got,
                            "want": want,
                            "leaks": bad[:3],
                        }
                    )
    base = lab.folder_of(seeds[0])
    tables = detectors.prepare(db.load_tables(next(base.glob("*.duckdb"))))
    for day in DAYS:  # the department 'All' is the sum of the three: timed on a few samples
        started = time.time()
        briefing.build(tables, pd.Timestamp(day), "All")
        seconds.append(time.time() - started)
    seconds.sort()
    return {
        "seeds": seeds,
        "days": list(DAYS),
        "cases": cases,
        "consistent": consistent,
        "leaks": leaked,
        "seconds_p95": round(seconds[int(0.95 * (len(seconds) - 1))], 3),
        "seconds_max": round(seconds[-1], 3),
        "problems": problems[:10],
    }


def check_marks(r: dict) -> list[tuple[str, bool, str]]:
    return [
        (
            "every number equals its source module",
            r["consistent"] / r["cases"] >= MARKS["min_consistency_share"],
            f"{r['consistent']} of {r['cases']} briefings (mark: {MARKS['min_consistency_share']:.0%})",
        ),
        (
            "each department sees only its own data",
            r["leaks"] <= MARKS["max_leaks"],
            f"{r['leaks']} leaks (mark: at most {MARKS['max_leaks']})",
        ),
        (
            "fast",
            r["seconds_p95"] <= MARKS["max_seconds_p95"],
            f"95th percentile {r['seconds_p95']} s, slowest {r['seconds_max']} s (mark: at most {MARKS['max_seconds_p95']} s)",
        ),
    ]


def report(r: dict) -> str:
    checks = check_marks(r)
    lines = [
        f"### The daily briefing ({len(r['seeds'])} factories, {len(r['days'])} days, three departments: {r['cases']} briefings)",
        "",
        "| Pass mark (written first) | Result | |",
        "|---|---|---|",
    ]
    lines += [f"| {name} | {text} | {'PASS' if ok else 'FAIL'} |" for name, ok, text in checks]
    lines += [
        f"\n**{sum(ok for _, ok, _ in checks)} of {len(checks)} marks passed.**",
        "",
        "**Read it with care:** this proves the briefing repeats its source modules correctly, shows each department only its own data and is fast. It does not prove that it is what a person needs this morning (nobody has used it), and the modules behind it have their own evaluations.",
    ]
    if r["problems"]:
        lines += ["", "First problems: " + json.dumps(r["problems"][:2])]
    return "\n".join(lines)


def finish(result: dict, seeds_text: str, seeds: list[int]) -> tuple[str, str]:
    """Save the run. Only a run of the FULL set of factories replaces the official report (briefing_eval.md and .json)."""
    text = report(result)
    partial = seeds != lab.parse_seeds(DEFAULT_SEEDS)
    saved = run_record.save_run(
        "briefing_eval",
        text,
        result,
        mode=f"partial: seeds {seeds_text}" if partial else "full",
        model=None,
        official=run_record.is_official(scripted=False, partial=partial),
        official_files={
            "briefing_eval.md": text + "\n",
            "briefing_eval.json": json.dumps(result, indent=1),
        },
        reason="a partial run" if partial else "",
    )
    return text, saved["note"]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--seeds",
        default=DEFAULT_SEEDS,
        help="for example 1001-1010,2001-2015 (the default is the full set)",
    )
    args = parser.parse_args()
    seeds = lab.parse_seeds(args.seeds)
    text, note = finish(evaluate(seeds), args.seeds, seeds)
    print(text)
    print(note)


if __name__ == "__main__":
    main()
