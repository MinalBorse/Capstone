# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
evaluation/run_cost_of_delay_eval.py - is the value at cost exact, and fast? (code only, no AI, free)

    uv run python evaluation/run_cost_of_delay_eval.py                       (all 25 cached factories, every vendor, three days: the full run, which replaces the official report)
    uv run python evaluation/run_cost_of_delay_eval.py --seeds 1001-1003     (a partial run: saved in evaluation/results/runs/, replaces nothing)

JUDGED. For every vendor of every factory on three days, radar/cost_of_delay.py (scope 'all', with a 1% penalty and a 10% carrying rate for 7 days) is compared with an INDEPENDENT
computation written here: the open units per product come from the independent walk of evaluation/run_impact_eval.py (up from the vendor's materials, plain loops) and the standard
unit cost from plain loops over the production orders. The products, units, unit costs, values and the cost of waiting must be identical. Also checked: no value is negative, no
rates means no cost, and the smaller scope ('after_shortage') never has a larger value than 'all'.
NOT JUDGED: whether a delay would really cost that much. Customer orders have no price and the app knows no penalty or carrying rate: the value is AT COST and the rates are the user's.
The pass marks are COST_OF_DELAY in evaluation/simulation_targets.py (written first).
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
from evaluation import run_impact_eval, run_record  # noqa: E402  the independent exposure walk; every run is saved
from evaluation.simulation_targets import COST_OF_DELAY as MARKS  # noqa: E402  the pass marks, written first
from evaluation.simulation_targets import IMPACT  # noqa: E402  the same three days as the impact chain
from radar import cost_of_delay, db, detectors  # noqa: E402

DEFAULT_SEEDS = "1001-1010,2001-2015"
DELAY, PENALTY, CARRYING = 7, 1.0, 10.0


def independent_unit_costs(tables: dict, as_of: pd.Timestamp) -> dict:
    """The standard cost of one good unit per product by plain loops: the last 20 finished orders on or before the as-of day, latest first."""
    total = {
        r.order_id: r.material_cost + r.labour_cost + r.machine_cost
        for r in tables["production_costs"].itertuples()
    }
    rows: dict = {}
    for r in tables["production_orders"].itertuples():
        if (
            pd.notna(r.actual_finish)
            and r.actual_finish <= as_of
            and r.qty_good > 0
            and r.order_id in total
        ):
            rows.setdefault(r.material_id, []).append(
                (r.actual_finish, r.order_id, total[r.order_id] / r.qty_good)
            )
    return {
        p: round(
            sum(c for _, _, c in sorted(v, reverse=True)[: cost_of_delay.ORDERS_BACK])
            / len(v[: cost_of_delay.ORDERS_BACK]),
            4,
        )
        for p, v in rows.items()
        if v
    }


def independent_estimate(tables: dict, as_of: pd.Timestamp, vendor: str, unit_costs: dict) -> dict:
    exposed = run_impact_eval.brute_force(tables, as_of, vendor)
    rows = [
        (p, v["units"], unit_costs[p], round(v["units"] * unit_costs[p], 2))
        for p, v in sorted(exposed.items())
        if v["units"] > 0 and p in unit_costs
    ]
    value = round(sum(r[3] for r in rows), 2)
    penalty = round(value * PENALTY / 100 * DELAY, 2)
    carrying = round(value * CARRYING / 100 * DELAY / 365, 2)
    return {
        "rows": sorted(rows),
        "value": value,
        "penalty": penalty,
        "carrying": carrying,
        "cost": round(penalty + carrying, 2),
    }


def matches(ours: dict, theirs: dict) -> bool:
    """The module's estimate and the independent one: the same products, units, unit costs, values and costs."""
    mine = {
        "rows": sorted(
            (p["product"], p["units"], p["unit_cost"], p["value"]) for p in ours["products"]
        ),
        "value": ours["totals"]["value"],
        "penalty": ours["totals"]["penalty"],
        "carrying": ours["totals"]["carrying"],
        "cost": ours["totals"]["cost"],
    }
    return mine == theirs


def evaluate(seeds: list[int]) -> dict:
    cases = exact = invariants = 0
    seconds, top_values = [], []
    for seed in seeds:
        folder = lab.folder_of(seed)
        tables = detectors.prepare(db.load_tables(next(folder.glob("*.duckdb"))))
        vendors = sorted(tables["vendors"]["vendor_id"])
        for day in IMPACT["as_of_days"]:
            as_of = pd.Timestamp(day)
            unit_costs = independent_unit_costs(tables, as_of)
            values = []
            for number, vendor in enumerate(vendors):
                started = time.time()
                ours = cost_of_delay.estimate(tables, as_of, vendor, DELAY, PENALTY, CARRYING)
                seconds.append(time.time() - started)
                cases += 1
                exact += matches(ours, independent_estimate(tables, as_of, vendor, unit_costs))
                ok = (
                    ours["totals"]["value"] >= 0
                    and cost_of_delay.estimate(tables, as_of, vendor)["totals"]["cost"] == 0.0
                )
                if (
                    number % 5 == 0
                ):  # the smaller scope is checked (and timed, it works out the run-out projection) on every fifth vendor
                    started = time.time()
                    smaller = cost_of_delay.estimate(
                        tables, as_of, vendor, DELAY, PENALTY, CARRYING, "after_shortage"
                    )
                    seconds.append(time.time() - started)
                    ok = ok and smaller["totals"]["value"] <= ours["totals"]["value"] + 0.005
                invariants += bool(ok)
                values.append(ours["totals"]["value"])
            top_values.append(max(values))
    seconds.sort()
    top_values.sort()
    return {
        "seeds": seeds,
        "days": list(IMPACT["as_of_days"]),
        "cases": cases,
        "exact": exact,
        "invariants": invariants,
        "seconds_p95": round(seconds[int(0.95 * (len(seconds) - 1))], 3),
        "seconds_max": round(seconds[-1], 3),
        "top_vendor_value_median": top_values[len(top_values) // 2],
        "top_vendor_value_max": top_values[-1],
    }


def check_marks(result: dict) -> list[tuple[str, bool, str]]:
    n = result["cases"]
    return [
        (
            "value and cost equal the independent computation",
            result["exact"] / n >= MARKS["min_exact_share"],
            f"{result['exact']} of {n} cases (mark: {MARKS['min_exact_share']:.0%})",
        ),
        (
            "fast",
            result["seconds_p95"] <= MARKS["max_seconds_p95"],
            f"95th percentile {result['seconds_p95']} s, slowest {result['seconds_max']} s (mark: at most {MARKS['max_seconds_p95']} s)",
        ),
    ]


def report(result: dict) -> str:
    checks = check_marks(result)
    lines = [
        f"### The cost of delay against an independent computation ({len(result['seeds'])} factories, {len(result['days'])} days, every vendor: {result['cases']} cases)",
        "",
        "| Pass mark (written first) | Result | |",
        "|---|---|---|",
    ]
    lines += [f"| {name} | {text} | {'PASS' if ok else 'FAIL'} |" for name, ok, text in checks]
    lines += [
        f"\n**{sum(ok for _, ok, _ in checks)} of {len(checks)} marks passed.** The invariants (no negative value, no rates means no cost, the smaller scope never larger) held in {result['invariants']} of {result['cases']} cases (reported).",
        "",
        f"Reported, not marked: the largest value at cost behind one vendor has a median of {result['top_vendor_value_median']:,.0f} per factory and day (at most {result['top_vendor_value_max']:,.0f}).",
        "",
        "**Read it with care:** this proves the arithmetic is exact. It does not prove what a delay would really cost: customer orders have no price, so the value is AT COST, and the penalty and carrying rates are the user's, not the app's.",
    ]
    return "\n".join(lines)


def finish(result: dict, seeds_text: str, seeds: list[int]) -> tuple[str, str]:
    """Save the run. Only a run of the FULL set of factories replaces the official report (cost_of_delay_eval.md and .json)."""
    text = report(result)
    partial = seeds != lab.parse_seeds(DEFAULT_SEEDS)
    saved = run_record.save_run(
        "cost_of_delay_eval",
        text,
        result,
        mode=f"partial: seeds {seeds_text}" if partial else "full",
        model=None,
        official=run_record.is_official(scripted=False, partial=partial),
        official_files={
            "cost_of_delay_eval.md": text + "\n",
            "cost_of_delay_eval.json": json.dumps(result, indent=1),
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
