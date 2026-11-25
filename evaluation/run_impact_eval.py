# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
evaluation/run_impact_eval.py - is the impact chain EXACT, private and fast? (code only, no AI, free)

    uv run python evaluation/run_impact_eval.py                       (all 25 cached factories, the full run: it replaces the official report)
    uv run python evaluation/run_impact_eval.py --seeds 1001-1003     (a partial run: it is saved in evaluation/results/runs/ and replaces nothing)

WHAT IS JUDGED. For every vendor of every factory at three as-of days, radar/impact.py is compared with an INDEPENDENT computation written here with a
different method: it walks UP from the vendor's materials to the products that use them (the module walks DOWN from each product) and counts open orders with
plain loops (the module uses table operations). They must agree on the exposed products, their open orders, units and customers, and the totals.
Also checked in every case: the totals add up, no order is counted twice, every exposed product really uses a material of the vendor, and the PURCHASING view
(no customer data) contains no customer id, no customer name and no sales order number.

WHAT IS NOT JUDGED. Whether an exposed order really becomes late: the practice data has no link between material shortages and late customer orders
(docs/README_full.md section 12p), so there is no truth to compare with. The pass marks are IMPACT in evaluation/simulation_targets.py (written first).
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
from evaluation.simulation_targets import IMPACT as MARKS  # noqa: E402  the pass marks, written first
from radar import db, detectors, impact  # noqa: E402

DEFAULT_SEEDS = "1001-1010,2001-2015"


def brute_force(tables: dict, as_of: pd.Timestamp, vendor_id: str) -> dict:
    """The same answer by a different method: walk UP from the vendor's materials, count open orders with plain loops."""
    mine = {r.material_id for r in tables["info_records"].itertuples() if r.vendor_id == vendor_id}
    edges = [(r.parent_material_id, r.child_material_id) for r in tables["bom"].itertuples()]
    above = set(mine)  # every material that contains one of the vendor's materials, at any level
    grew = True
    while grew:
        grew = False
        for parent, child in edges:
            if child in above and parent not in above:
                above.add(parent)
                grew = True
    shipped: dict = {}
    for r in tables["deliveries"].itertuples():
        if r.ship_date <= as_of:
            shipped[r.sales_order_id] = shipped.get(r.sales_order_id, 0) + r.qty_shipped
    per_product: dict = {}
    for r in tables["sales_orders"].itertuples():
        if r.order_date <= as_of and r.material_id in above:
            left = r.qty - shipped.get(r.sales_order_id, 0)
            if left > 0:
                slot = per_product.setdefault(
                    r.material_id, {"orders": 0, "units": 0, "customers": set()}
                )
                slot["orders"] += 1
                slot["units"] += left
                slot["customers"].add(r.customer_id)
    for r in tables[
        "production_orders"
    ].itertuples():  # a product that is made but has no open order is still exposed
        if r.material_id in above:
            per_product.setdefault(r.material_id, {"orders": 0, "units": 0, "customers": set()})
    return per_product


def forbidden_for(tables: dict) -> dict:
    """What the Purchasing view must never contain: customer ids, sales order numbers (as whole words) and customer names (as text)."""
    return {
        "words": set(tables["customers"]["customer_id"])
        | set(tables["sales_orders"]["sales_order_id"]),
        "names": [n for n in tables["customers"]["customer_name"] if n],
    }


def compare(
    tables: dict, as_of: pd.Timestamp, vendor_id: str, forbidden: dict | None = None
) -> dict:
    """One case: the module against the brute force, plus the invariants and the privacy check of the product view."""
    forbidden = forbidden or forbidden_for(tables)
    result = impact.impact_of_vendor(tables, as_of, vendor_id, with_runout=False)
    truth = brute_force(tables, as_of, vendor_id)
    ours = {
        p["product"]: (p["open_orders"], p["open_units"], p["customers"])
        for p in result["products"]
    }
    theirs = {
        product: (v["orders"], v["units"], len(v["customers"])) for product, v in truth.items()
    }
    exact = (
        ours == theirs
        and result["totals"]["orders"] == sum(v["orders"] for v in truth.values())
        and result["totals"]["units"] == sum(v["units"] for v in truth.values())
    )
    all_customers = set().union(*[v["customers"] for v in truth.values()]) if truth else set()
    exact = exact and result["totals"]["customers"] == len(all_customers)
    mine = set(impact.vendor_materials(tables, vendor_id))
    kids = impact._children(tables)
    invariants = (
        result["totals"]["orders"] == sum(p["open_orders"] for p in result["products"])
        and result["totals"]["units"] == sum(p["open_units"] for p in result["products"])
        and sum(c["units"] for c in result["customers"]) == result["totals"]["units"]
        and sum(c["orders"] for c in result["customers"]) == result["totals"]["orders"]
        and len({p["product"] for p in result["products"]}) == len(result["products"])
        and all(
            set(p["uses"]) & set(impact.bom_closure(tables, p["product"], kids)) & mine
            for p in result["products"]
        )
    )
    text = impact.impact_as_text(result, "product", limit=20)
    words = set(re.findall(r"[A-Za-z0-9]+", text))
    leaks = (
        sorted(words & forbidden["words"])
        + [n for n in forbidden["names"] if n in text]
        + [w for w in ("units", "open customer order") if w in text]
    )
    return {
        "exact": bool(exact),
        "invariants": bool(invariants),
        "leaks": len(leaks),
        "orders": result["totals"]["orders"],
        "products": len(result["products"]),
    }


def evaluate(seeds: list[int], days: tuple[str, ...]) -> dict:
    cases, timings, shares = [], [], []
    for seed in seeds:
        folder = lab.folder_of(seed)
        tables = detectors.prepare(db.load_tables(next(folder.glob("*.duckdb"))))
        vendors = sorted(tables["vendors"]["vendor_id"])
        forbidden = forbidden_for(tables)
        for day in days:
            as_of = pd.Timestamp(day)
            open_total = max(len(impact.open_orders(tables, as_of)), 1)
            per_vendor = []
            for number, vendor in enumerate(vendors):
                case = compare(tables, as_of, vendor, forbidden)
                cases.append({"seed": seed, "as_of": day, "vendor": vendor, **case})
                per_vendor.append(case["orders"] / open_total)
                if (
                    number % 5 == 0
                ):  # the speed is measured on every fifth vendor, WITH the run-out link (the whole chain)
                    started = time.time()
                    impact.impact_of_vendor(tables, as_of, vendor)
                    timings.append(time.time() - started)
            shares.append(max(per_vendor))
    timings.sort()
    return {
        "seeds": seeds,
        "as_of_days": list(days),
        "cases": len(cases),
        "exact": sum(c["exact"] for c in cases),
        "invariants": sum(c["invariants"] for c in cases),
        "leaks": sum(c["leaks"] for c in cases),
        "seconds_p95": round(timings[int(0.95 * (len(timings) - 1))], 3) if timings else 0.0,
        "seconds_max": round(timings[-1], 3) if timings else 0.0,
        "timed_calls": len(timings),
        "top_vendor_share_median": round(sorted(shares)[len(shares) // 2], 3),
        "top_vendor_share_max": round(max(shares), 3),
        "mismatches": [c for c in cases if not c["exact"] or not c["invariants"]][:10],
    }


def check_marks(result: dict) -> list[tuple[str, bool, str]]:
    n = result["cases"]
    return [
        (
            "exact match with the independent computation",
            result["exact"] / n >= MARKS["min_exact_match_share"],
            f"{result['exact']} of {n} cases (mark: {MARKS['min_exact_match_share']:.0%})",
        ),
        (
            "invariants hold",
            result["invariants"] / n >= MARKS["min_invariants_share"],
            f"{result['invariants']} of {n} cases (mark: {MARKS['min_invariants_share']:.0%})",
        ),
        (
            "no customer data in the Purchasing view",
            result["leaks"] <= MARKS["max_leaks_in_product_view"],
            f"{result['leaks']} leaks (mark: at most {MARKS['max_leaks_in_product_view']})",
        ),
        (
            "fast",
            result["seconds_p95"] <= MARKS["max_seconds_p95"],
            f"95th percentile {result['seconds_p95']} s, slowest {result['seconds_max']} s over {result['timed_calls']} calls (mark: at most {MARKS['max_seconds_p95']} s)",
        ),
    ]


def report(result: dict) -> str:
    checks = check_marks(result)
    lines = [
        f"### The impact chain against an independent computation ({len(result['seeds'])} factories, {len(result['as_of_days'])} as-of days, every vendor: {result['cases']} cases)",
        "",
        "| Pass mark (written first) | Result | |",
        "|---|---|---|",
    ]
    lines += [f"| {name} | {text} | {'PASS' if ok else 'FAIL'} |" for name, ok, text in checks]
    lines.append(f"\n**{sum(ok for _, ok, _ in checks)} of {len(checks)} marks passed.**")
    lines += [
        "",
        f"Reported, not marked: the vendor with the most exposure stands behind a median of {result['top_vendor_share_median']:.0%} of the open customer orders in a factory (at most {result['top_vendor_share_max']:.0%}).",
        "",
        "**Read it with care:** this proves the chain is exact, private and fast. It does not prove that an exposed order becomes late: the practice data has no link between material shortages and late customer orders.",
    ]
    if result["mismatches"]:
        lines += ["", "First mismatches: " + json.dumps(result["mismatches"][:3])]
    return "\n".join(lines)


def finish(result: dict, seeds_text: str, seeds: list[int]) -> tuple[str, str]:
    """Save the run. Only a run of the FULL set of factories replaces the official report (impact_eval.md and .json)."""
    text = report(result)
    partial = seeds != lab.parse_seeds(DEFAULT_SEEDS)
    saved = run_record.save_run(
        "impact_eval",
        text,
        result,
        mode=f"partial: seeds {seeds_text}" if partial else "full",
        model=None,
        official=run_record.is_official(scripted=False, partial=partial),
        official_files={
            "impact_eval.md": text + "\n",
            "impact_eval.json": json.dumps(result, indent=1),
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
    text, note = finish(evaluate(seeds, MARKS["as_of_days"]), args.seeds, seeds)
    print(text)
    print(note)


if __name__ == "__main__":
    main()
