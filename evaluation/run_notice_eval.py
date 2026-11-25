# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
evaluation/run_notice_eval.py - are the customer notices right, honest and private? (code only, no AI, free)

    uv run python evaluation/run_notice_eval.py                       (all 25 cached factories, four days each: the full run, which replaces the official report)
    uv run python evaluation/run_notice_eval.py --seeds 1001-1003     (a partial run: saved in evaluation/results/runs/, replaces nothing)

JUDGED, for every factory on four days (2026-03-01, 05-01, 07-01, 09-01):
  1. THE ORDERS. The watch list of radar/notice.py is compared with an INDEPENDENT computation written here with a different method (it walks UP from each vendor's materials to
     the products that use them and counts open orders with plain loops): the same orders, exactly.
  2. HONESTY AND PRIVACY. Every draft passes notice.honesty_problems (the two sentences that make it honest are there; no vendor, material or stock figure; no promise; no word that
     says an order WILL be late) and the privacy check, and holds no e-mail address.
NOT JUDGED: whether a customer would be glad of the notice, or whether a watched order is really late (the practice data has no link between shortages and late orders).
The pass marks are NOTICE in evaluation/simulation_targets.py (written first).
"""

import argparse
import json
import sys
import time
from collections import Counter
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from evaluation import cause_lab as lab  # noqa: E402  (the cached random factories)
from evaluation import run_record  # noqa: E402  every run is saved; only a full run replaces the official report
from evaluation.simulation_targets import NOTICE as MARKS  # noqa: E402  the pass marks, written first
from radar import db, detectors, notice, privacy, runout  # noqa: E402

DEFAULT_SEEDS = "1001-1010,2001-2015"
DAYS = ("2026-03-01", "2026-05-01", "2026-07-01", "2026-09-01")
LIKELY = ("below safety now", "urgent", "watch")


def independent_watch(tables: dict, as_of: pd.Timestamp, rows: list[dict]) -> set[str]:
    """The same watch list by a different method: walk UP from each vendor's materials to the products, count open orders with loops."""
    by_stock = {(r["plant_id"], r["material_id"]): r for r in rows}
    edges = [(r.parent_material_id, r.child_material_id) for r in tables["bom"].itertuples()]

    def above(material: str) -> set:
        found, grew = {material}, True
        while grew:
            grew = False
            for parent, child in edges:
                if child in found and parent not in found:
                    found.add(parent)
                    grew = True
        return found

    plants: dict = {}
    for r in tables["production_orders"].itertuples():
        plants.setdefault(r.material_id, Counter())[r.plant_id] += 1
    home = {
        p: sorted(c.items(), key=lambda kv: (-kv[1], kv[0]))[0][0] for p, c in plants.items()
    }  # the plant that makes most of it; a tie goes to the lower id
    shipped: dict = {}
    for r in tables["deliveries"].itertuples():
        if r.ship_date <= as_of:
            shipped[r.sales_order_id] = shipped.get(r.sales_order_id, 0) + r.qty_shipped
    open_by_product: dict = {}
    for r in tables["sales_orders"].itertuples():
        if r.order_date <= as_of and r.qty - shipped.get(r.sales_order_id, 0) > 0:
            open_by_product.setdefault(r.material_id, []).append(
                (r.sales_order_id, r.requested_date)
            )
    flagged: set = set()
    for record in tables["info_records"].itertuples():
        for product in above(record.material_id) - {record.material_id}:
            row = by_stock.get((home.get(product), record.material_id))
            if row is None or row["status"] not in LIKELY:
                continue
            date = (
                as_of
                if row["status"] == "below safety now"
                else as_of + pd.Timedelta(days=row["warning_day"])
            )
            flagged |= {
                order_id for order_id, due in open_by_product.get(product, []) if due >= date
            }
    return flagged


def evaluate(seeds: list[int]) -> dict:
    cases = exact = drafts = honest = personal = watched = 0
    seconds, problems = [], []
    for seed in seeds:
        folder = lab.folder_of(seed)
        tables = detectors.prepare(db.load_tables(next(folder.glob("*.duckdb"))))
        for day in DAYS:
            as_of = pd.Timestamp(day)
            started = time.time()
            watch = notice.watch_orders(tables, as_of)
            seconds.append(time.time() - started)
            cases += 1
            truth = independent_watch(tables, as_of, runout.runout_rows(tables, as_of))
            ours = set(watch["sales_order_id"])
            exact += ours == truth
            watched += len(ours)
            if ours != truth:
                problems.append(
                    {
                        "seed": seed,
                        "as_of": day,
                        "only_ours": sorted(ours - truth)[:3],
                        "only_independent": sorted(truth - ours)[:3],
                    }
                )
            for customer in sorted(watch["customer_id"].unique()):
                draft = notice.draft_notice(tables, as_of, customer, watch)
                drafts += 1
                issues = notice.honesty_problems(draft, tables)
                honest += not issues
                personal += (
                    privacy.contains_personal_data(draft["subject"] + " " + draft["body"])
                    or "@" in draft["body"]
                )
                if issues:
                    problems.append(
                        {"seed": seed, "as_of": day, "customer": customer, "issues": issues[:3]}
                    )
    seconds.sort()
    return {
        "seeds": seeds,
        "days": list(DAYS),
        "cases": cases,
        "orders_exact": exact,
        "drafts": drafts,
        "honest_drafts": honest,
        "personal_data_in_drafts": int(personal),
        "watched_orders": watched,
        "seconds_p95": round(seconds[int(0.95 * (len(seconds) - 1))], 3) if seconds else 0.0,
        "problems": problems[:10],
    }


def check_marks(result: dict) -> list[tuple[str, bool, str]]:
    n, d = result["cases"], max(result["drafts"], 1)
    return [
        (
            "the watched orders equal the independent computation",
            result["orders_exact"] / n >= MARKS["min_orders_exact_share"],
            f"{result['orders_exact']} of {n} cases (mark: {MARKS['min_orders_exact_share']:.0%})",
        ),
        (
            "every draft is honest",
            result["honest_drafts"] / d >= MARKS["min_honesty_share"],
            f"{result['honest_drafts']} of {result['drafts']} drafts (mark: {MARKS['min_honesty_share']:.0%})",
        ),
        (
            "no personal data in a draft",
            result["personal_data_in_drafts"] <= MARKS["max_personal_data_in_drafts"],
            f"{result['personal_data_in_drafts']} (mark: at most {MARKS['max_personal_data_in_drafts']})",
        ),
    ]


def report(result: dict) -> str:
    checks = check_marks(result)
    lines = [
        f"### The customer notice ({len(result['seeds'])} factories, {len(result['days'])} days each: {result['cases']} cases, {result['drafts']} drafts, {result['watched_orders']} watched orders)",
        "",
        "| Pass mark (written first) | Result | |",
        "|---|---|---|",
    ]
    lines += [f"| {name} | {text} | {'PASS' if ok else 'FAIL'} |" for name, ok, text in checks]
    lines += [
        f"\n**{sum(ok for _, ok, _ in checks)} of {len(checks)} marks passed.** The watch list takes {result['seconds_p95']} s at the 95th percentile (reported, not marked).",
        "",
        "**Read it with care:** this proves the drafts list the right orders and say only what is honest. It does not prove that a customer would be glad of the notice, or that a watched order will be late: the practice data has no link between shortages and late orders. The app never sends a notice.",
    ]
    if result["problems"]:
        lines += ["", "First problems: " + json.dumps(result["problems"][:3])]
    return "\n".join(lines)


def finish(result: dict, seeds_text: str, seeds: list[int]) -> tuple[str, str]:
    """Save the run. Only a run of the FULL set of factories replaces the official report (notice_eval.md and .json)."""
    text = report(result)
    partial = seeds != lab.parse_seeds(DEFAULT_SEEDS)
    saved = run_record.save_run(
        "notice_eval",
        text,
        result,
        mode=f"partial: seeds {seeds_text}" if partial else "full",
        model=None,
        official=run_record.is_official(scripted=False, partial=partial),
        official_files={
            "notice_eval.md": text + "\n",
            "notice_eval.json": json.dumps(result, indent=1),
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
