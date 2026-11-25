# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
evaluation/run_runout_eval.py - does the run-out projection warn BEFORE stock really falls below its safety level? (code only, no AI, free)

    uv run python evaluation/run_runout_eval.py --seeds 1001-1010 --label tuning
    uv run python evaluation/run_runout_eval.py --seeds 2001-2015 --label confirm

THE QUESTION. On a given day (the "as-of" day) the projection looks at the stock, the use and the open orders and says "stock goes below the
safety level on day N". The data keeps going, so we can check what REALLY happened in the next 30 days: a warning is RIGHT if stock really did
fall below its safety level within 30 days. Each case is one material at one plant on one as-of day (every 14 days across the year).

THE VARIANTS (the same cases for all)
    cover   no open orders at all: "does the stock last 30 days at today's use?"            (the simplest rule)
    naive   the existing projection in radar/whatif.py: every open order arrives on its PROMISED date
    risk    the same projection, but each open order arrives when this vendor USUALLY delivers (promised date plus its typical lateness)
    rhythm  'risk', and the usual ordering rhythm continues: further orders are placed as often and as large as the last ones (the 'likely' tier)
    rhythm_wide  the same, warning above the safety stock (margin 1.5): the 'likely' and 'possible' tiers together
    rhythm  'risk', and the usual ordering rhythm continues: further orders are placed as often and as large as the last ones

NO PEEKING. The projection only receives what was known on the as-of day (radar/whatif.py filters by date). The truth uses the days after it.
The factories come from the cause lab cache (evaluation/cause_lab.py). Tune on one set of seeds and confirm ONCE on another.
The pass marks are RUNOUT in evaluation/simulation_targets.py (written first).
"""

import argparse
import json
import math
import sys
import time
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from evaluation import cause_lab as lab  # noqa: E402  (folders of the cached random factories)
from evaluation.simulation_targets import RUNOUT as MARKS  # noqa: E402  the pass marks, written first
from radar import db, detectors, runout, whatif  # noqa: E402

RESULTS = ROOT / "evaluation" / "results"
JUDGED_DAYS = 30  # a warning is judged on the next 30 days
STEP_DAYS = 14  # one as-of day every 14 days
FIRST_DAY, LAST_DAY = (
    pd.Timestamp("2025-10-15"),
    pd.Timestamp("2026-08-31"),
)  # room for history before, and 30 days of truth after
VARIANTS = ("cover", "naive", "risk", "rhythm", "rhythm_wide")
OPTIONS = {  # what each variant switches on in the projection of radar/whatif.py
    "naive": {},
    "risk": {"risk_adjust": True},
    "rhythm": {"risk_adjust": True, "replenish": True},
    "rhythm_wide": {"risk_adjust": True, "replenish": True},
}


def pairs(tables: dict) -> list[tuple[str, str]]:
    """Every (plant, material) that has both a safety stock and stock snapshots."""
    have = set(
        map(
            tuple,
            tables["stock_snapshot"][["plant_id", "material_id"]].drop_duplicates().values.tolist(),
        )
    )
    return sorted(
        p
        for p in map(tuple, tables["material_plant"][["plant_id", "material_id"]].values.tolist())
        if p in have
    )


def truth_day(
    tables: dict, plant: str, material: str, as_of: pd.Timestamp, days: int = JUDGED_DAYS
) -> int | None:
    """The first day (1 = tomorrow) in the next `days` days on which stock REALLY was below its safety stock, else None."""
    snap = tables["stock_snapshot"]
    safety = tables["material_plant"]
    safety = float(
        safety[(safety["plant_id"] == plant) & (safety["material_id"] == material)][
            "safety_stock_qty"
        ].iloc[0]
    )
    future = snap[
        (snap["plant_id"] == plant)
        & (snap["material_id"] == material)
        & (snap["snapshot_date"] > as_of)
        & (snap["snapshot_date"] <= as_of + pd.Timedelta(days=days))
    ]
    low = future[future["stock_qty"] < safety].sort_values("snapshot_date")
    return None if low.empty else int((low.iloc[0]["snapshot_date"] - as_of).days)


def predicted_day(
    tables: dict,
    plant: str,
    material: str,
    as_of: pd.Timestamp,
    variant: str,
    margin: float | None = None,
    usage_factor: float | None = None,
) -> int | None:
    """The day (1 = tomorrow) the variant says stock goes below safety, else None. Only what was known on the as-of day goes in.
    cover, naive and risk use the plain safety level and the plain use; rhythm uses the settings of radar/runout.py unless others are given."""
    if variant == "cover":
        p = whatif.projection(tables, as_of, plant, material, horizon=1)
        if p is None or p["daily_usage"] == 0:
            return None
        return max(1, math.ceil((p["stock_now"] - p["safety_stock"]) / p["daily_usage"]))
    p = whatif.projection(
        tables, as_of, plant, material, horizon=JUDGED_DAYS + 30, **OPTIONS[variant]
    )
    if p is None:
        return None
    if variant in ("rhythm", "rhythm_wide"):
        default = runout.LIKELY_MARGIN if variant == "rhythm" else runout.POSSIBLE_MARGIN
        return runout.warning_day(
            p,
            default if margin is None else margin,
            runout.USAGE_FACTOR if usage_factor is None else usage_factor,
            JUDGED_DAYS + 30,
        )
    return runout.warning_day(p, 1.0, 1.0, JUDGED_DAYS + 30)


def score(rows: list[dict]) -> dict:
    """Precision, recall, F1 and the date error. A warning is a prediction within the judged days; right if stock really fell below safety."""
    tp = sum(
        1
        for r in rows
        if r["predicted"] is not None and r["predicted"] <= JUDGED_DAYS and r["actual"] is not None
    )
    fp = sum(
        1
        for r in rows
        if r["predicted"] is not None and r["predicted"] <= JUDGED_DAYS and r["actual"] is None
    )
    fn = sum(
        1
        for r in rows
        if (r["predicted"] is None or r["predicted"] > JUDGED_DAYS) and r["actual"] is not None
    )
    tn = len(rows) - tp - fp - fn
    precision = tp / (tp + fp) if tp + fp else None
    recall = tp / (tp + fn) if tp + fn else None
    f1 = 2 * precision * recall / (precision + recall) if precision and recall else 0.0
    errors = [
        abs(r["predicted"] - r["actual"])
        for r in rows
        if r["predicted"] is not None and r["predicted"] <= JUDGED_DAYS and r["actual"] is not None
    ]
    return {
        "cases": len(rows),
        "events": tp + fn,
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "tn": tn,
        "precision": precision,
        "recall": recall,
        "f1": f1,
        "mean_days_error": sum(errors) / len(errors) if errors else None,
    }


def evaluate(seeds: list[int], variants: tuple[str, ...]) -> dict:
    rows = {v: [] for v in variants}
    per_seed = []
    for seed in seeds:
        folder = lab.folder_of(seed)
        tables = detectors.prepare(db.load_tables(next(folder.glob("*.duckdb"))))
        days = pd.date_range(FIRST_DAY, LAST_DAY, freq=f"{STEP_DAYS}D")
        seed_rows = {v: [] for v in variants}
        for as_of in days:
            for plant, material in pairs(tables):
                actual = truth_day(tables, plant, material, as_of)
                for v in variants:
                    seed_rows[v].append(
                        {
                            "seed": seed,
                            "as_of": str(as_of.date()),
                            "plant": plant,
                            "material": material,
                            "actual": actual,
                            "predicted": predicted_day(tables, plant, material, as_of, v),
                        }
                    )
        for v in variants:
            rows[v] += seed_rows[v]
        per_seed.append({"seed": seed, **{v: score(seed_rows[v]) for v in variants}})
    return {
        "seeds": seeds,
        "variants": list(variants),
        "judged_days": JUDGED_DAYS,
        "overall": {v: score(rows[v]) for v in variants},
        "per_seed": per_seed,
    }


def sweep(
    seeds: list[int], margins=(1.0, 1.1, 1.2, 1.3, 1.5), usage_factors=(1.0, 1.1, 1.2)
) -> list[dict]:
    """The rhythm variant at several settings, from ONE projection per case. For choosing the settings on the TUNING factories only."""
    cases = []
    for seed in seeds:
        folder = lab.folder_of(seed)
        tables = detectors.prepare(db.load_tables(next(folder.glob("*.duckdb"))))
        for as_of in pd.date_range(FIRST_DAY, LAST_DAY, freq=f"{STEP_DAYS}D"):
            for plant, material in pairs(tables):
                p = whatif.projection(
                    tables, as_of, plant, material, horizon=JUDGED_DAYS + 30, **OPTIONS["rhythm"]
                )
                if p is not None:
                    cases.append((p, truth_day(tables, plant, material, as_of)))
    out = []
    for margin in margins:
        for factor in usage_factors:
            rows = [
                {
                    "actual": actual,
                    "predicted": runout.warning_day(p, margin, factor, JUDGED_DAYS + 30),
                }
                for p, actual in cases
            ]
            out.append({"margin": margin, "usage_factor": factor, **score(rows)})
    return out


def sweep_report(rows: list[dict]) -> str:
    lines = [
        "| Margin | Use factor | Precision | Recall | F1 | Mean date error (days) |",
        "|---|---|---|---|---|---|",
    ]
    for r in rows:
        lines.append(
            f"| {r['margin']} | {r['usage_factor']} | {fmt(r['precision'])} | {fmt(r['recall'])} | {fmt(r['f1'])} | {fmt(r['mean_days_error'], False)} |"
        )
    return "\n".join(lines)


def fmt(value, percent=True):
    if value is None:
        return "-"
    return f"{value:.0%}" if percent else f"{value:.1f}"


def report(result: dict, label: str) -> str:
    lines = [f"### Run-out warnings against what really happened ({label}: seeds {result['seeds'][0]} to {result['seeds'][-1]})", "",
             f"Each case is one material at one plant on one as-of day. A warning is a prediction that stock goes below its safety level within {result['judged_days']} days; it is right if that really happened.", "",
             "| Variant | Cases | Real events | Precision | Recall | F1 | Mean date error (days) |", "|---|---|---|---|---|---|---|"]  # fmt: skip
    for v in result["variants"]:
        s = result["overall"][v]
        lines.append(
            f"| {v} | {s['cases']} | {s['events']} ({s['events'] / s['cases']:.0%}) | {fmt(s['precision'])} | {fmt(s['recall'])} | {fmt(s['f1'])} | {fmt(s['mean_days_error'], False)} |"
        )
    return "\n".join(lines)


def seconds_for_a_full_table(seed: int) -> float:
    """How long a table for EVERY stock of one factory takes (the pass mark is 5 seconds)."""
    folder = lab.folder_of(seed)
    tables = detectors.prepare(db.load_tables(next(folder.glob("*.duckdb"))))
    started = time.time()
    runout.runout_rows(tables, pd.Timestamp("2026-03-01"))
    return time.time() - started


def combine(labels: list[str]) -> dict:
    """Merge partial runs of the SAME seeds (the run is too long for one go) into one result, and time a full table."""
    parts = [
        json.loads((RESULTS / f"runout_{label}.json").read_text(encoding="utf-8"))
        for label in labels
    ]
    assert all(part["seeds"] == parts[0]["seeds"] for part in parts), (
        "the partial runs must use the same seeds"
    )
    merged = {seed["seed"]: {} for seed in parts[0]["per_seed"]}
    for part in parts:
        for seed in part["per_seed"]:
            merged[seed["seed"]].update({k: v for k, v in seed.items() if k != "seed"})
    return {
        "seeds": parts[0]["seeds"],
        "variants": [v for part in parts for v in part["variants"]],
        "judged_days": parts[0]["judged_days"],
        "overall": {k: v for part in parts for k, v in part["overall"].items()},
        "per_seed": [{"seed": seed, **row} for seed, row in merged.items()],
        "seconds_full_table": round(seconds_for_a_full_table(parts[0]["seeds"][0]), 2),
    }


def check_marks(result: dict) -> list[tuple[str, bool, str]]:
    """The registered marks (RUNOUT in evaluation/simulation_targets.py) against a result."""
    o = result["overall"]
    naive, risk, rhythm = o["naive"], o["risk"], o["rhythm"]
    return [
        (
            "rhythm: precision",
            rhythm["precision"] >= MARKS["rhythm_min_precision"],
            f"{rhythm['precision']:.0%} (mark at least {MARKS['rhythm_min_precision']:.0%})",
        ),
        (
            "rhythm: recall",
            rhythm["recall"] >= MARKS["rhythm_min_recall"],
            f"{rhythm['recall']:.0%} (mark at least {MARKS['rhythm_min_recall']:.0%})",
        ),
        (
            "rhythm: F1 gain over the existing projection",
            rhythm["f1"] - naive["f1"] >= MARKS["rhythm_min_f1_gain_over_naive"] - 1e-9,
            f"{rhythm['f1'] - naive['f1']:+.0%} points (mark at least +{MARKS['rhythm_min_f1_gain_over_naive']:.0%})",
        ),
        (
            "rhythm: mean date error",
            rhythm["mean_days_error"] <= MARKS["rhythm_max_mean_days_error"],
            f"{rhythm['mean_days_error']:.1f} days (mark at most {MARKS['rhythm_max_mean_days_error']})",
        ),
        (
            "risk alone: no worse than the existing projection",
            risk["f1"] >= naive["f1"] - MARKS["risk_max_f1_loss_vs_naive"],
            f"F1 {risk['f1']:.0%} against {naive['f1']:.0%} (mark: loss at most {MARKS['risk_max_f1_loss_vs_naive']:.0%})",
        ),
        (
            "a full table is quick",
            result["seconds_full_table"] <= MARKS["max_seconds_for_a_full_table"],
            f"{result['seconds_full_table']} s (mark at most {MARKS['max_seconds_for_a_full_table']} s)",
        ),
    ]


def marks_report(result: dict) -> str:
    checks = check_marks(result)
    lines = [
        "",
        "#### Pass marks (written first, counted on this set)",
        "",
        "| Mark | Result | |",
        "|---|---|---|",
    ]
    lines += [f"| {name} | {text} | {'PASS' if ok else 'FAIL'} |" for name, ok, text in checks]
    lines.append(f"\n**{sum(ok for _, ok, _ in checks)} of {len(checks)} marks passed.**")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--seeds", required=True, help="for example 1001-1010")
    parser.add_argument(
        "--label",
        required=True,
        help="the result files are runout_<label>.json and .md (nothing else is overwritten)",
    )
    parser.add_argument("--variants", default=",".join(VARIANTS))
    parser.add_argument(
        "--sweep",
        action="store_true",
        help="try the rhythm variant at several settings (use on the TUNING seeds only)",
    )
    parser.add_argument(
        "--combine",
        default="",
        help="merge partial runs of the same seeds, for example confirm_a,confirm_b",
    )
    args = parser.parse_args()
    variants = tuple(v.strip() for v in args.variants.split(",") if v.strip())
    if args.combine:
        result = combine([c.strip() for c in args.combine.split(",") if c.strip()])
        text = report(result, args.label) + "\n" + marks_report(result)
        RESULTS.mkdir(parents=True, exist_ok=True)
        (RESULTS / f"runout_{args.label}.json").write_text(
            json.dumps(result, indent=1), encoding="utf-8"
        )
        (RESULTS / f"runout_{args.label}.md").write_text(text + "\n", encoding="utf-8")
        print(text)
        return
    if args.sweep:
        rows = sweep(lab.parse_seeds(args.seeds))
        RESULTS.mkdir(parents=True, exist_ok=True)
        (RESULTS / f"runout_{args.label}_sweep.json").write_text(
            json.dumps(rows, indent=1), encoding="utf-8"
        )
        print(sweep_report(rows))
        return
    result = evaluate(lab.parse_seeds(args.seeds), variants)
    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / f"runout_{args.label}.json").write_text(
        json.dumps(result, indent=1), encoding="utf-8"
    )
    text = report(result, args.label)
    (RESULTS / f"runout_{args.label}.md").write_text(text + "\n", encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
