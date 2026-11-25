# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
evaluation/run_readiness_eval.py - does the readiness look-ahead find the production orders that really start late? (code only, no AI, free)

    uv run python evaluation/run_readiness_eval.py --sets tuning     (the tuning factories only: a partial run, saved but it replaces nothing)
    uv run python evaluation/run_readiness_eval.py                   (tuning AND confirmation: the full run, which replaces the official report)

TWO QUESTIONS.
  1. THE REQUIREMENT. For every finished production order, is the material requirement from the bill of materials within 5% of what was really consumed (consumption table)?
  2. THE LOOK-AHEAD. Every 7 days, the production orders planned to start in the next 7 days are looked at (radar/readiness.py). An order is FLAGGED when it is short of a material.
     It REALLY STARTED LATE when its actual start is after its planned start. Precision = flagged and late / flagged; recall = flagged and late / late.
     COMPARED WITH the habit "a material the order needs is already below its safety stock".
The marks are READINESS in evaluation/simulation_targets.py (written first) and are judged on the CONFIRMATION factories (seeds 2001-2015).
"""

import argparse
import json
import sys
import time
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from evaluation import cause_lab as lab  # noqa: E402  (the cached random factories)
from evaluation import run_record  # noqa: E402  every run is saved; only a full run replaces the official report
from evaluation.simulation_targets import READINESS as MARKS  # noqa: E402  the pass marks, written first
from radar import db, detectors, impact, readiness  # noqa: E402


def requirement_check(tables: dict) -> tuple[int, int]:
    """(rows within 5% of what was consumed, rows compared) over every finished production order."""
    kids = impact._children(tables)
    consumed = tables["consumption"].groupby(["order_id", "material_id"])["qty"].sum().to_dict()
    within = total = 0
    closures: dict = {}
    for order in tables["production_orders"].itertuples():
        if pd.isna(order.actual_finish):
            continue
        need = closures.setdefault(
            order.material_id, impact.bom_closure(tables, order.material_id, kids)
        )
        for material, per_unit in need.items():
            if (order.order_id, material) in consumed:
                total += 1
                within += (
                    abs(consumed[(order.order_id, material)] / (per_unit * order.qty_started) - 1)
                    < 0.05
                )
    return within, total


def evaluate(seeds: list[int]) -> dict:
    grid = pd.date_range(
        MARKS["as_of_first"], MARKS["as_of_last"], freq=f"{MARKS['as_of_step_days']}D"
    )
    within = rows_total = 0
    tp = fp = fn = btp = bfp = bfn = orders = late_total = 0
    seconds = []
    for seed in seeds:
        folder = lab.folder_of(seed)
        tables = detectors.prepare(db.load_tables(next(folder.glob("*.duckdb"))))
        w, n = requirement_check(tables)
        within, rows_total = within + w, rows_total + n
        started = tables["production_orders"].set_index("order_id")
        for as_of in grid:
            clock = time.time()
            rows = readiness.look_ahead(tables, as_of, MARKS["horizon_days"])
            seconds.append(time.time() - clock)
            for row in rows:
                order = started.loc[row["order_id"]]
                late = (
                    pd.notna(order["actual_start"])
                    and order["actual_start"] > order["planned_start"]
                )
                flagged, base = row["short"], bool(row["below_safety"])
                orders += 1
                late_total += late
                tp += flagged and late
                fp += flagged and not late
                fn += (not flagged) and late
                btp += base and late
                bfp += base and not late
                bfn += (not base) and late
    return {
        "seeds": seeds,
        "requirement_rows": rows_total,
        "requirement_within_5pct": round(within / rows_total, 4),
        "orders": orders,
        "late_starts": int(late_total),
        "precision": round(tp / (tp + fp), 4) if tp + fp else 0.0,
        "recall": round(tp / (tp + fn), 4) if tp + fn else 0.0,
        "flagged_share": round((tp + fp) / orders, 4),
        "baseline_precision": round(btp / (btp + bfp), 4) if btp + bfp else 0.0,
        "baseline_recall": round(btp / (btp + bfn), 4) if btp + bfn else 0.0,
        "base_rate_late": round(late_total / orders, 4),
        "seconds_max": round(max(seconds), 3),
    }


def check_marks(r: dict) -> list[tuple[str, bool, str]]:
    gain = r["precision"] - r["baseline_precision"]
    return [
        (
            "requirement within 5% of what was consumed",
            r["requirement_within_5pct"] >= MARKS["min_requirement_within_5pct_share"],
            f"{r['requirement_within_5pct']:.1%} of {r['requirement_rows']} rows (mark: at least {MARKS['min_requirement_within_5pct_share']:.0%})",
        ),
        (
            "precision of the short flag",
            r["precision"] >= MARKS["min_precision"],
            f"{r['precision']:.1%} (mark: at least {MARKS['min_precision']:.0%})",
        ),
        (
            "recall of the short flag",
            r["recall"] >= MARKS["min_recall"],
            f"{r['recall']:.1%} (mark: at least {MARKS['min_recall']:.0%})",
        ),
        (
            "precision gain over 'a component is below safety'",
            gain >= MARKS["min_precision_gain_over_below_safety"],
            f"{gain * 100:+.1f} points (mark: at least {MARKS['min_precision_gain_over_below_safety'] * 100:.0f})",
        ),
        (
            "speed for one look-ahead of one factory",
            r["seconds_max"] <= MARKS["max_seconds"],
            f"slowest {r['seconds_max']} s (mark: at most {MARKS['max_seconds']} s)",
        ),
    ]


def table(r: dict, title: str) -> list[str]:
    return [
        f"### {title} ({len(r['seeds'])} factories, {r['orders']} orders looked at, {r['late_starts']} really started late = {r['base_rate_late']:.1%})",
        "",
        "| Flag | Precision | Recall | Flags |",
        "|---|---|---|---|",
        f"| **short of a material** (the look-ahead) | {r['precision']:.1%} | {r['recall']:.1%} | {r['flagged_share']:.1%} of orders |",
        f"| a component already below its safety stock (the habit) | {r['baseline_precision']:.1%} | {r['baseline_recall']:.1%} | |",
    ]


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
        "**Read it with care:** 'really started late' means the actual start is after the planned start. The look-ahead ignores what orders already running still consume and trusts promised delivery dates; it does not say why a start is late.",
    ]
    return "\n".join(lines)


def finish(results: dict, full: bool) -> tuple[str, str]:
    """Save the run. Only the full run (tuning and confirmation factories) replaces the official report (readiness_eval.md and .json)."""
    text = report(results)
    saved = run_record.save_run(
        "readiness_eval",
        text,
        results,
        mode="full" if full else f"partial: {', '.join(results)} only",
        model=None,
        official=run_record.is_official(scripted=False, partial=not full),
        official_files={
            "readiness_eval.md": text + "\n",
            "readiness_eval.json": json.dumps(results, indent=1),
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
