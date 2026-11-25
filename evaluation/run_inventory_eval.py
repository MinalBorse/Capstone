# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
evaluation/run_inventory_eval.py - does the inventory advice point at the right stocks? (code only, no AI, free)

    uv run python evaluation/run_inventory_eval.py --sets tuning     (the tuning factories only: a partial run, saved but it replaces nothing)
    uv run python evaluation/run_inventory_eval.py                   (tuning AND confirmation: the full run, which replaces the official report)

A CASE is a stock (plant and material) that production orders need in the next 90 days, on one of three days. THE TRUTH: did one of those production orders start late (actual start after
the planned start)? The late-start RATE of the stocks advised RAISE is compared with that of the stocks with no advice, and so is the rate of the stocks that hold TOO MUCH (a safety stock more
than twice what the data needs, or more than two lots on hand above it). Also checked: the safety stock the data supports equals an INDEPENDENT computation of the same formula (plain loops),
and the advice flags neither (almost) nothing nor (almost) everything. The marks are INVENTORY in evaluation/simulation_targets.py (written first), judged on the CONFIRMATION factories.
"""

import argparse
import json
import math
import statistics
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from evaluation import cause_lab as lab  # noqa: E402  (the cached random factories)
from evaluation import run_record  # noqa: E402  every run is saved; only a full run replaces the official report
from evaluation.simulation_targets import INVENTORY as MARKS  # noqa: E402  the pass marks, written first
from radar import db, detectors, impact, inventory  # noqa: E402

TUNING = list(range(1001, 1011))
CONFIRM = list(range(2001, 2016))


def independent_needed(
    tables: dict, as_of: pd.Timestamp, plant: str, material: str, planned_lead: int
) -> float:
    """The same formula with plain loops (no table operations): the safety stock the data supports."""
    plant_of = {r.order_id: r.plant_id for r in tables["production_orders"].itertuples()}
    start = as_of - pd.Timedelta(days=inventory.USAGE_DAYS)
    by_day: dict = {}
    for r in tables["consumption"].itertuples():
        if (
            r.material_id == material
            and plant_of.get(r.order_id) == plant
            and start < r.posting_date <= as_of
        ):
            by_day[r.posting_date] = by_day.get(r.posting_date, 0.0) + r.qty
    series = [
        by_day.get(start + pd.Timedelta(days=n), 0.0) for n in range(1, inventory.USAGE_DAYS + 1)
    ]
    d = sum(series) / len(series)
    s_d2 = sum((x - d) ** 2 for x in series) / len(series)
    got = []
    for r in tables["purchase_orders"].itertuples():
        if (
            r.plant_id == plant
            and r.material_id == material
            and r.order_date <= as_of
            and pd.notna(r.goods_receipt_date)
            and pd.notna(r.gr_posting_date)
            and r.gr_posting_date <= as_of
        ):
            got.append(
                (r.order_date, r.po_id, r.po_item, (r.goods_receipt_date - r.order_date).days)
            )
    leads = [x[3] for x in sorted(got)]
    lead = statistics.median(leads[-5:]) if len(leads) >= 3 else planned_lead
    s_l = statistics.pstdev(leads[-8:]) if len(leads) >= 3 else 0.0
    return inventory.Z * math.sqrt(lead * s_d2 + d * d * s_l * s_l)


def evaluate(seeds: list[int]) -> dict:
    cases = exact = compared = 0
    groups = {
        "raise": [0, 0],
        "too_much": [0, 0],
        "none": [0, 0],
        "naive": [0, 0],
    }  # [stocks, with a late start]
    flagged_raise = 0
    for seed in seeds:
        folder = lab.folder_of(seed)
        tables = detectors.prepare(db.load_tables(next(folder.glob("*.duckdb"))))
        kids = impact._children(tables)
        closures = {
            p: set(impact.bom_closure(tables, p, kids))
            for p in tables["production_orders"]["material_id"].unique()
        }
        orders = tables["production_orders"].assign(
            late=lambda d: d["actual_start"].notna() & (d["actual_start"] > d["planned_start"])
        )
        planned = (
            tables["material_plant"]
            .set_index(["plant_id", "material_id"])["planned_lead_time_days"]
            .to_dict()
        )
        for day in MARKS["as_of_days"]:
            as_of = pd.Timestamp(day)
            window = orders[
                (orders["planned_start"] > as_of)
                & (orders["planned_start"] <= as_of + pd.Timedelta(days=MARKS["window_days"]))
            ]
            for row in inventory.stock_advice(tables, as_of):
                need = independent_needed(
                    tables,
                    as_of,
                    row["plant"],
                    row["material"],
                    int(planned[(row["plant"], row["material"])]),
                )
                compared += 1
                exact += abs(round(need, 1) - row["safety_needed"]) < 0.051
                mine = window[
                    (window["plant_id"] == row["plant"])
                    & window["material_id"].map(lambda p, m=row["material"], c=closures: m in c[p])
                ]
                if mine.empty:
                    continue
                cases += 1
                late = bool(mine["late"].any())
                name = (
                    "raise"
                    if row["advice"] == "raise"
                    else "too_much"
                    if (row["advice"] == "trim" or row["excess"])
                    else "none"
                )
                groups[name][0] += 1
                groups[name][1] += late
                flagged_raise += row["advice"] == "raise"
                if row["stock_now"] < 1.3 * row["safety_now"]:
                    groups["naive"][0] += 1
                    groups["naive"][1] += late
    rate = {k: (v[1] / v[0] if v[0] else 0.0) for k, v in groups.items()}
    all_rows = sum(v[0] for k, v in groups.items() if k != "naive")
    return {
        "seeds": seeds,
        "stock_cases": cases,
        "safety_exact": exact,
        "safety_compared": compared,
        "groups": {k: {"stocks": v[0], "late_rate": round(rate[k], 4)} for k, v in groups.items()},
        "raise_lift": round(rate["raise"] / rate["none"], 3) if rate["none"] else 0.0,
        "too_much_ratio": round(rate["too_much"] / rate["none"], 3) if rate["none"] else 0.0,
        "naive_lift": round(rate["naive"] / rate["none"], 3) if rate["none"] else 0.0,
        "raise_share": round(flagged_raise / all_rows, 4) if all_rows else 0.0,
    }


def check_marks(r: dict) -> list[tuple[str, bool, str]]:
    return [
        (
            "late-start rate of the RAISE stocks against the unflagged",
            r["raise_lift"] >= MARKS["min_raise_lift"],
            f"{r['raise_lift']:.2f} times (mark: at least {MARKS['min_raise_lift']:.2f})",
        ),
        (
            "late-start rate of the TOO MUCH stocks against the unflagged",
            r["too_much_ratio"] <= MARKS["max_excess_ratio"],
            f"{r['too_much_ratio']:.2f} times (mark: at most {MARKS['max_excess_ratio']:.2f})",
        ),
        (
            "the raise advice flags a sensible share",
            MARKS["min_flagged_share"] <= r["raise_share"] <= MARKS["max_flagged_share"],
            f"{r['raise_share']:.1%} (mark: between {MARKS['min_flagged_share']:.0%} and {MARKS['max_flagged_share']:.0%})",
        ),
        (
            "the safety stock equals the independent computation",
            r["safety_exact"] / r["safety_compared"] >= MARKS["min_exact_share"],
            f"{r['safety_exact']} of {r['safety_compared']} stock-days (mark: {MARKS['min_exact_share']:.0%})",
        ),
    ]


def table(r: dict, title: str) -> list[str]:
    g = r["groups"]
    return [
        f"### {title} ({len(r['seeds'])} factories, {r['stock_cases']} stock cases)",
        "",
        "| Group | Stocks | Late-start rate in the next 90 days |",
        "|---|---|---|",
        f"| advised RAISE | {g['raise']['stocks']} | {g['raise']['late_rate']:.1%} |",
        f"| TOO MUCH (safety too high, or over two lots on hand above it) | {g['too_much']['stocks']} | {g['too_much']['late_rate']:.1%} |",
        f"| no advice | {g['none']['stocks']} | {g['none']['late_rate']:.1%} |",
        f"| the habit: stock on hand under 1.3 times its safety stock | {g['naive']['stocks']} | {g['naive']['late_rate']:.1%} |",
        "",
        f"Raise lift {r['raise_lift']:.2f} times; too-much ratio {r['too_much_ratio']:.2f} times; the habit's lift {r['naive_lift']:.2f} times; raise advice flags {r['raise_share']:.1%} of the stocks.",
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
        "**Read it with care:** 'late start' means a production order that needs the stock started after its planned start, for any reason. The advice is a standard formula; it knows nothing of price, shelf life or space, and changing a safety stock is a decision for a person.",
    ]
    return "\n".join(lines)


def finish(results: dict, full: bool) -> tuple[str, str]:
    """Save the run. Only the full run (tuning and confirmation factories) replaces the official report (inventory_eval.md and .json)."""
    text = report(results)
    saved = run_record.save_run(
        "inventory_eval",
        text,
        results,
        mode="full" if full else f"partial: {', '.join(results)} only",
        model=None,
        official=run_record.is_official(scripted=False, partial=not full),
        official_files={
            "inventory_eval.md": text + "\n",
            "inventory_eval.json": json.dumps(results, indent=1),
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
        results["tuning"] = evaluate(TUNING)
    if args.sets in ("confirm", "both"):
        results["confirm"] = evaluate(CONFIRM)
    text, note = finish(results, full=args.sets == "both")
    print(text)
    print(note)


if __name__ == "__main__":
    main()
