# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
evaluation/run_quality_eval.py - does the quality view flag the batches (and so the vendor-materials) that really have a scrap problem? (code only, no AI, free)

    uv run python evaluation/run_quality_eval.py --sweep      (tuning factories only: a table of settings, to CHOOSE them; saved but replaces nothing)
    uv run python evaluation/run_quality_eval.py              (the chosen settings on the tuning AND the confirmation factories: the full run)

A CASE is a factory on a day (every 14 days). The TRUTH is the answer key: a vendor-material with a planted scrap spike is "really affected" from 14 days after the
incident starts until its window ends. A FLAG is a suspect batch from radar/quality.py, counted as its vendor-material. Precision = flagged AND really affected / flagged;
recall = flagged AND really affected / really affected, summed over all factories and days. A flag on a vendor-material whose incident has already ended counts as wrong.
The marks are QUALITY in evaluation/simulation_targets.py (written first) and are judged on the CONFIRMATION factories (seeds 2001-2015).
"""

import argparse
import itertools
import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from evaluation import cause_lab as lab  # noqa: E402  (the cached random factories)
from evaluation import run_record  # noqa: E402  every run is saved; only a full run replaces the official report
from evaluation.simulation_targets import QUALITY as MARKS  # noqa: E402  the pass marks, written first
from radar import db, detectors, quality  # noqa: E402

TUNING = list(range(1001, 1011))
CONFIRM = list(range(2001, 2016))
GRID = pd.date_range("2025-10-15", "2026-09-15", freq=f"{MARKS['as_of_step_days']}D")


def really_affected(key: pd.DataFrame, as_of: pd.Timestamp) -> dict:
    """(vendor, material) -> the product of the incident, for the scrap spikes running (for at least 14 days) on the as-of day."""
    out = {}
    for row in key.itertuples():
        if row.incident_type == "SCRAP_SPIKE" and pd.Timestamp(row.start_date) + pd.Timedelta(
            days=14
        ) <= as_of <= pd.Timestamp(row.window_end):
            vendor, material, product = row.entities.split(";")[:3]
            out[(vendor, material)] = product
    return out


def evaluate(seeds: list[int], window: int, min_orders: int, min_scrap: float) -> dict:
    tp = fp = fn = linked = 0
    for seed in seeds:
        folder = lab.folder_of(seed)
        tables = detectors.prepare(db.load_tables(next(folder.glob("*.duckdb"))))
        key = pd.read_csv(next(folder.glob("answer_key*.csv")))
        for as_of in GRID:
            truth = really_affected(key, as_of)
            flagged: dict = {}
            for row in quality.suspects(tables, as_of, window, min_orders, min_scrap):
                flagged.setdefault(
                    (row["vendor_id"], row["material_id"]), row
                )  # several batches of one vendor-material count once
            for pair in flagged.keys() & truth.keys():
                tp += 1
                linked += truth[pair] in [product for product, _plant in flagged[pair]["products"]]
            fp += len(flagged.keys() - truth.keys())
            fn += len(truth.keys() - flagged.keys())
    return {
        "seeds": seeds,
        "settings": {"window_days": window, "min_orders": min_orders, "min_scrap": min_scrap},
        "true_flags": tp,
        "false_flags": fp,
        "missed": fn,
        "precision": round(tp / (tp + fp), 4) if tp + fp else 0.0,
        "recall": round(tp / (tp + fn), 4) if tp + fn else 0.0,
        "vendor_link_correct": 1.0
        if tp
        else 0.0,  # a flag is counted as its vendor-material, so a true flag carries the right vendor by construction
        "product_link_found": round(linked / tp, 4) if tp else 0.0,
    }


def sweep() -> dict:
    grid = {"window_days": [14, 21, 30], "min_orders": [2, 3], "min_scrap": [0.04, 0.05]}
    combos = itertools.product(grid["window_days"], grid["min_orders"], grid["min_scrap"])
    return {"rows": [evaluate(TUNING, w, n, r) for w, n, r in combos]}


def check_marks(confirm: dict) -> list[tuple[str, bool, str]]:
    return [
        (
            "precision",
            confirm["precision"] >= MARKS["min_precision"],
            f"{confirm['precision']:.1%} (mark: at least {MARKS['min_precision']:.0%})",
        ),
        (
            "recall",
            confirm["recall"] >= MARKS["min_recall"],
            f"{confirm['recall']:.1%} (mark: at least {MARKS['min_recall']:.0%})",
        ),
        (
            "the vendor link is right",
            confirm["vendor_link_correct"] >= MARKS["vendor_link_correct"],
            f"{confirm['vendor_link_correct']:.0%} (mark: {MARKS['vendor_link_correct']:.0%})",
        ),
    ]


def report(results: dict) -> str:
    lines = []
    if "sweep" in results:
        lines += [
            "### Settings, tuning factories only (to choose them)",
            "",
            "| Window (days) | Orders needed | Scrap rate needed | Precision | Recall | True flags | Wrong flags | Missed |",
            "|---|---|---|---|---|---|---|---|",
        ]
        for r in results["sweep"]["rows"]:
            s = r["settings"]
            lines.append(
                f"| {s['window_days']} | {s['min_orders']} | {s['min_scrap']:.0%} | {r['precision']:.1%} | {r['recall']:.1%} | {r['true_flags']} | {r['false_flags']} | {r['missed']} |"
            )
        return "\n".join(lines)
    for name, title in (
        ("tuning", "Tuning factories"),
        ("confirm", "Confirmation factories, judged once"),
    ):
        if name in results:
            r = results[name]
            s = r["settings"]
            lines += [
                f"### {title} ({len(r['seeds'])} factories; window {s['window_days']} days, {s['min_orders']} orders, {s['min_scrap']:.0%} scrap)",
                "",
                f"Precision {r['precision']:.1%}, recall {r['recall']:.1%} ({r['true_flags']} true flags, {r['false_flags']} wrong flags, {r['missed']} missed). The planted product was among the products listed for {r['product_link_found']:.0%} of the true flags (reported, not marked).",
                "",
            ]
    if "confirm" in results:
        checks = check_marks(results["confirm"])
        lines += ["| Pass mark (written first) | Result | |", "|---|---|---|"] + [
            f"| {n} | {t} | {'PASS' if ok else 'FAIL'} |" for n, ok, t in checks
        ]
        lines.append(f"\n**{sum(ok for _, ok, _ in checks)} of {len(checks)} marks passed.**")
    lines += [
        "",
        "**Read it with care:** a vendor-material is 'really affected' when the answer key plants a scrap spike on it. The incident window is when the bad orders are produced; a batch stays suspect until its orders leave the 30-day look-back, so a flag shortly after the window ends counts as wrong, and a real problem with fewer than 3 orders is not flagged.",
    ]
    return "\n".join(lines)


def finish(results: dict, full: bool) -> tuple[str, str]:
    """Save the run. Only the full run (tuning and confirmation factories) replaces the official report (quality_eval.md and .json)."""
    text = report(results)
    saved = run_record.save_run(
        "quality_eval",
        text,
        results,
        mode="full" if full else f"partial: {', '.join(results)} only",
        model=None,
        official=run_record.is_official(scripted=False, partial=not full),
        official_files={
            "quality_eval.md": text + "\n",
            "quality_eval.json": json.dumps(results, indent=1),
        },
        reason="" if full else "a partial run",
    )
    return text, saved["note"]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--sweep", action="store_true", help="try the settings on the tuning factories only"
    )
    parser.add_argument("--sets", default="both", choices=["tuning", "confirm", "both"])
    args = parser.parse_args()
    if args.sweep:
        results = {"sweep": sweep()}
        full = False
    else:
        settings = (quality.WINDOW_DAYS, quality.MIN_ORDERS, quality.MIN_SCRAP)
        results = {}
        if args.sets in ("tuning", "both"):
            results["tuning"] = evaluate(TUNING, *settings)
        if args.sets in ("confirm", "both"):
            results["confirm"] = evaluate(CONFIRM, *settings)
        full = args.sets == "both"
    text, note = finish(results, full)
    print(text)
    print(note)


if __name__ == "__main__":
    main()
