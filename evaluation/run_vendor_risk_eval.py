# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
evaluation/run_vendor_risk_eval.py - does the vendor risk ranking find the vendors that really have a problem? (code only, no AI, free)

    uv run python evaluation/run_vendor_risk_eval.py --sets tuning     (the tuning factories only: a partial run, saved but it replaces nothing)
    uv run python evaluation/run_vendor_risk_eval.py                   (tuning AND confirmation: the full run, which replaces the official report)

A CASE is a factory on a day when at least one vendor-related incident (lead-time drift, scrap spike or price jump, from the answer key) had been running for at least
21 days and had not ended. The question: of the vendors with such an incident, how many are among the 3 worst of the 10 vendors? (recall at 3, averaged over the cases)
COMPARED WITH: the scorecard's headline (lowest on-time share over 180 days), the highest mean lateness over 90 days, each single signal alone, and chance (3 of 10).
The marks are RISK_RANKING in evaluation/simulation_targets.py (written first) and are judged on the CONFIRMATION factories only (seeds 2001-2015).
"""

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from evaluation import cause_lab as lab  # noqa: E402  (the cached random factories)
from evaluation import run_record  # noqa: E402  every run is saved; only a full run replaces the official report
from evaluation.simulation_targets import RISK_RANKING as MARKS  # noqa: E402  the pass marks, written first
from radar import db, detectors, vendor_risk  # noqa: E402

VENDOR_TYPES = {
    "SUPPLIER_LEADTIME_DRIFT": "lead-time drift",
    "SCRAP_SPIKE": "scrap spike",
    "PRICE_JUMP": "price jump",
}
VARIANTS = [
    "risk ranking",
    "on-time share (baseline)",
    "mean lateness (baseline)",
    *[f"{s} alone" for s in vendor_risk.SIGNALS],
]


def active_vendors(key: pd.DataFrame, as_of: pd.Timestamp) -> dict:
    """vendor -> incident kind, for the vendor-related incidents running (for at least `active_after_days` days) on the as-of day."""
    wait = pd.Timedelta(days=MARKS["active_after_days"])
    out = {}
    for row in key.itertuples():
        if row.incident_type in VENDOR_TYPES and pd.Timestamp(
            row.start_date
        ) + wait <= as_of <= pd.Timestamp(row.window_end):
            out[row.entities.split(";")[0]] = VENDOR_TYPES[row.incident_type]
    return out


def top3(values: pd.Series, worst_high: bool = True) -> list[str]:
    """The three worst vendors; ties are broken by vendor id so that every run gives the same answer."""
    frame = pd.DataFrame({"v": values, "id": values.index})
    return frame.sort_values(["v", "id"], ascending=[not worst_high, True]).index[:3].tolist()


def baselines(tables: dict, as_of: pd.Timestamp) -> dict:
    """The two orderings people already have: the lowest on-time share (180 days) and the highest mean lateness (90 days)."""
    vendors = sorted(tables["vendors"]["vendor_id"])
    po = tables["purchase_orders"]
    received = po[po["goods_receipt_date"].notna() & (po["goods_receipt_date"] <= as_of)].copy()
    received["late_days"] = (received["goods_receipt_date"] - received["promised_date"]).dt.days
    last180 = received[received["goods_receipt_date"] > as_of - pd.Timedelta(days=180)]
    last90 = received[received["goods_receipt_date"] > as_of - pd.Timedelta(days=90)]
    on_time = (
        last180.groupby("vendor_id")["late_days"]
        .apply(lambda s: (s <= 0).mean())
        .reindex(vendors)
        .fillna(1.0)
    )
    lateness = last90.groupby("vendor_id")["late_days"].mean().reindex(vendors).fillna(0.0)
    return {
        "on-time share (baseline)": top3(on_time, worst_high=False),
        "mean lateness (baseline)": top3(lateness),
    }


def evaluate(seeds: list[int]) -> dict:
    grid = pd.date_range(
        MARKS["as_of_first"], MARKS["as_of_last"], freq=f"{MARKS['as_of_step_days']}D"
    )
    recalls = {v: [] for v in VARIANTS}
    by_kind = {v: {} for v in ("risk ranking", "on-time share (baseline)")}
    seconds = []
    for seed in seeds:
        folder = lab.folder_of(seed)
        tables = detectors.prepare(db.load_tables(next(folder.glob("*.duckdb"))))
        key = pd.read_csv(next(folder.glob("answer_key*.csv")))
        for as_of in grid:
            active = active_vendors(key, as_of)
            if not active:
                continue
            started = time.time()
            rows = vendor_risk.rank_vendors(tables, as_of)
            seconds.append(time.time() - started)
            raw = pd.DataFrame({r["vendor_id"]: r["signals"] for r in rows}).T
            picks = {"risk ranking": [r["vendor_id"] for r in rows[:3]], **baselines(tables, as_of)}
            picks |= {f"{s} alone": top3(raw[s]) for s in vendor_risk.SIGNALS}
            for name, chosen in picks.items():
                recalls[name].append(len(set(chosen) & set(active)) / len(active))
                if name in by_kind:
                    for vendor, kind in active.items():
                        by_kind[name].setdefault(kind, []).append(vendor in chosen)
    return {
        "seeds": seeds,
        "cases": len(recalls["risk ranking"]),
        "recall_at_3": {v: round(float(np.mean(r)), 4) for v, r in recalls.items()},
        "by_incident_kind": {
            name: {k: [round(float(np.mean(h)), 3), len(h)] for k, h in kinds.items()}
            for name, kinds in by_kind.items()
        },
        "seconds_max": round(max(seconds), 3) if seconds else 0.0,
        "chance": 0.3,
    }


def check_marks(confirm: dict) -> list[tuple[str, bool, str]]:
    r = confirm["recall_at_3"]
    gain = r["risk ranking"] - r["on-time share (baseline)"]
    return [
        (
            "recall at 3 of the risk ranking",
            r["risk ranking"] >= MARKS["min_recall_at_3"],
            f"{r['risk ranking']:.1%} (mark: at least {MARKS['min_recall_at_3']:.0%})",
        ),
        (
            "gain over the on-time share ordering",
            gain >= MARKS["min_gain_over_on_time_share"],
            f"{gain * 100:+.1f} points (mark: at least {MARKS['min_gain_over_on_time_share'] * 100:.0f})",
        ),
        (
            "speed for all vendors of one factory",
            confirm["seconds_max"] <= MARKS["max_seconds"],
            f"slowest {confirm['seconds_max']} s (mark: at most {MARKS['max_seconds']} s)",
        ),
    ]


def table(result: dict, title: str) -> list[str]:
    lines = [
        f"### {title} ({len(result['seeds'])} factories, {result['cases']} cases)",
        "",
        "| Ordering | Affected vendors found in the top 3 |",
        "|---|---|",
    ]
    lines += [f"| {name} | {share:.1%} |" for name, share in result["recall_at_3"].items()]
    lines.append(f"| chance (3 of 10) | {result['chance']:.1%} |")
    kinds = result["by_incident_kind"]
    lines += [
        "",
        "By kind of incident (the share of affected vendors found in the top 3, and how many):",
        "",
        "| Incident | risk ranking | on-time share |",
        "|---|---|---|",
    ]
    for kind in sorted(kinds["risk ranking"]):
        a, b = kinds["risk ranking"][kind], kinds["on-time share (baseline)"].get(kind, [0, 0])
        lines.append(f"| {kind} | {a[0]:.0%} of {a[1]} | {b[0]:.0%} of {b[1]} |")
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
        lines += [f"| {name} | {text} | {'PASS' if ok else 'FAIL'} |" for name, ok, text in checks]
        lines.append(f"\n**{sum(ok for _, ok, _ in checks)} of {len(checks)} marks passed.**")
    lines += [
        "",
        "**Read it with care:** an affected vendor is one with a planted incident in the answer key. The ranking orders vendors by warning signs; it does not say whose fault anything is, and a vendor can look late because of a wrong planned lead time in our own data.",
    ]
    return "\n".join(lines)


def finish(results: dict, full: bool) -> tuple[str, str]:
    """Save the run. Only the full run (tuning and confirmation factories) replaces the official report (vendor_risk_eval.md and .json)."""
    text = report(results)
    saved = run_record.save_run(
        "vendor_risk_eval",
        text,
        results,
        mode="full" if full else f"partial: {', '.join(results)} only",
        model=None,
        official=run_record.is_official(scripted=False, partial=not full),
        official_files={
            "vendor_risk_eval.md": text + "\n",
            "vendor_risk_eval.json": json.dumps(results, indent=1),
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
