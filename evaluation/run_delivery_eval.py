# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
evaluation/run_delivery_eval.py - does the OTIF bridge point at the problem we planted, and stay quiet when nothing happened?

HOW TO RUN (free, a few seconds per dataset, no AI):
    uv run python evaluation/run_delivery_eval.py

The pass marks are in evaluation/delivery_targets.py. They were written BEFORE the first run.
The result is written to evaluation/results/delivery_eval.md. A target that fails is reported as FAIL, not hidden.
"""

import sys
from datetime import timedelta
from pathlib import Path

PROJECT_ROOT = (
    Path(__file__).resolve().parent.parent
)  # so the script also runs as "python evaluation/run_delivery_eval.py"
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import pandas as pd  # noqa: E402

from datasets.ebike import catalog as cat  # noqa: E402
from datasets.ebike import generate  # noqa: E402
from evaluation import delivery_targets as goals  # noqa: E402
from radar import delivery, detectors  # noqa: E402

RESULTS_DIR = Path(__file__).resolve().parent / "results"
DATASETS = (("dev", 42), ("heldout", 7), ("validation", 2026))
AS_OF = "2026-09-30"  # the last day of the practice data
START = pd.Timestamp(*cat.START_DATE)


def day(n: int) -> pd.Timestamp:
    """Day number -> calendar date (day 0 is the first day of the data)."""
    return START + timedelta(days=int(n))


def rank_of(bridge: delivery.Bridge, entity: str):
    """1 = the biggest negative contributor. None when the entity is not in the comparison."""
    rows = bridge.rows.reset_index(drop=True)
    hit = rows.index[rows["entity"] == entity]
    return None if len(hit) == 0 else int(hit[0]) + 1


def compare(
    lines: pd.DataFrame,
    before: tuple,
    after: tuple,
    planted: str | None,
    label: str,
    dataset: str,
    side: str,
) -> dict:
    """One comparison: the rank of the planted entity, its points, whether it is a signal, the top 3 and the exactness check."""
    result = delivery.bridge(
        lines, (day(before[0]), day(before[1])), (day(after[0]), day(after[1]))
    )
    top = result.rows.head(3)
    mine = result.rows[result.rows["entity"] == planted] if planted else result.rows.iloc[0:0]
    big = result.rows[result.rows["total_points"].abs() >= goals.QUIET_LIMIT_POINTS]
    return {
        "dataset": dataset,
        "side": side,
        "comparison": label,
        "planted": planted or "-",
        "rank": rank_of(result, planted) if planted else None,
        "planted_points": float(mine["total_points"].iloc[0]) if len(mine) else None,
        "planted_signal": str(mine["signal"].iloc[0]) if len(mine) else "-",
        "top3": ", ".join(f"{r.entity} {r.total_points:+.1f}" for r in top.itertuples()),
        "change": result.change_points,
        "worst_abs": float(result.rows["total_points"].abs().max()),
        "big_parts": int(len(big)),
        "big_parts_noise": int((big["signal"] == "within noise").sum()),
        "check": result.check(),
        "lines": f"{result.lines_before} -> {result.lines_after}",
    }


def evaluate(datasets=DATASETS) -> dict:
    """Run every comparison on every dataset and judge the five targets."""
    rows = []
    for name, seed in datasets:
        tables, _ = generate.simulate(name, seed)
        tables = detectors.prepare(tables)
        plan = cat.INCIDENT_PLANS[name]
        supplier = delivery.supplier_lines(tables, AS_OF)
        customer = delivery.customer_lines(tables, AS_OF)
        end_day = (pd.Timestamp(AS_OF) - START).days
        i1 = plan["I1"]  # the vendor that slows down
        after_start = i1["start_day"] + i1["ramp_days"]
        rows.append(
            compare(
                supplier,
                (i1["start_day"] - goals.BEFORE_DAYS, i1["start_day"] - 1),
                (after_start, min(after_start + goals.AFTER_DAYS - 1, end_day)),
                i1["vendor"],
                "I1 vendor slows down",
                name,
                "supplier",
            )
        )
        if "I6" in plan:
            i6 = plan["I6"]
            rows.append(
                compare(
                    supplier,
                    (i6["from_day"] - goals.BEFORE_DAYS, i6["from_day"] - 1),
                    (i6["from_day"], i6["from_day"] + goals.AFTER_DAYS - 1),
                    i6["vendor"],
                    "I6 vendor delivers short",
                    name,
                    "supplier",
                )
            )
        if "I7" in plan:
            i7 = plan["I7"]
            first_due = i7["from_day"] + 7  # orders are due 7 days after they are placed
            rows.append(
                compare(
                    customer,
                    (first_due - goals.BEFORE_DAYS, first_due - 1),
                    (first_due, first_due + goals.AFTER_DAYS - 1),
                    i7["customer"],
                    "I7 customer orders held",
                    name,
                    "customer",
                )
            )
        for side, lines in (("supplier", supplier), ("customer", customer)):
            rows.append(
                compare(
                    lines,
                    goals.QUIET_BEFORE,
                    goals.QUIET_AFTER,
                    None,
                    "quiet period (no problem)",
                    name,
                    side,
                )
            )
    frame = pd.DataFrame(rows)
    verdicts = {}
    verdicts["T1_exact"] = bool((frame["check"] < goals.EXACT_TOLERANCE).all())
    short = frame[(frame["dataset"] == "validation") & frame["comparison"].str.startswith("I6")]
    verdicts["T2_short_vendor"] = bool(len(short) == 1 and short["rank"].iloc[0] == 1)
    held = frame[(frame["dataset"] == "validation") & frame["comparison"].str.startswith("I7")]
    verdicts["T3_held_customer"] = bool(len(held) == 1 and held["rank"].iloc[0] == 1)
    slow = frame[frame["comparison"].str.startswith("I1")]
    verdicts["T4_slow_vendor"] = bool(
        int((slow["rank"].fillna(99) <= goals.SLOW_VENDOR_TOP_N).sum())
        >= goals.SLOW_VENDOR_MIN_DATASETS
    )
    quiet = frame[frame["comparison"].str.startswith("quiet")]
    verdicts["T5_quiet"] = bool((quiet["worst_abs"] < goals.QUIET_LIMIT_POINTS).all())
    return {"rows": frame, "verdicts": verdicts}


def report(outcome: dict) -> str:
    """The result as a markdown report."""
    frame, verdicts = outcome["rows"], outcome["verdicts"]
    lines = [
        "# Delivery performance: does the OTIF bridge find the planted problem?",
        "",
        "Pass marks written before the first run: `evaluation/delivery_targets.py`. No AI, no cost. Run: `uv run python evaluation/run_delivery_eval.py`.",
        "",
        "| Target | Result |",
        "|---|---|",
    ]
    for key, text in goals.TARGETS.items():
        lines.append(f"| {key}: {text} | **{'PASS' if verdicts[key] else 'FAIL'}** |")
    lines += [
        "",
        "## Every comparison",
        "",
        "| Dataset | Side | Comparison | Planted | Rank of planted | Its points | Real change? | Top 3 contributors (points) | OTIF change | Biggest single part | Parts minus total |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for r in frame.itertuples():
        rank = "-" if pd.isna(r.rank) else f"{int(r.rank)}"
        points = "-" if pd.isna(r.planted_points) else f"{r.planted_points:+.1f}"
        lines.append(
            f"| {r.dataset} | {r.side} | {r.comparison} | {r.planted} | {rank} | {points} | {r.planted_signal} | {r.top3} | {r.change:+.1f} | {r.worst_abs:.1f} | {r.check:.1e} |"
        )
    lines += [
        "",
        "Rank 1 = the biggest negative contributor. Points are percentage points of OTIF.",
        "",
    ]
    post = posthoc(frame)
    lines += [
        "## Added after T5 failed (NOT pre-registered): the signal-or-noise safeguard",
        "",
        "In the quiet comparisons single vendors moved by several points through chance alone. The bridge therefore marks every entity",
        '"signal" or "within noise" (a change smaller than two standard errors). This section checks that safeguard on the same comparisons.',
        "It was chosen after seeing the T5 result, so it is a finding about a fix, not a pass mark that was set in advance.",
        "",
        f"- Planted problems marked **signal**: {post['planted_signal']} of {post['planted_total']}.",
        f"- Contributions of {goals.QUIET_LIMIT_POINTS:.0f} points or more in the quiet comparisons: {post['quiet_big']}; of these, marked **within noise**: {post['quiet_big_noise']}.",
        f"- Contributions of {goals.QUIET_LIMIT_POINTS:.0f} points or more in ALL comparisons: {post['all_big']}; marked within noise: {post['all_big_noise']}.",
        "",
        "Planted problems NOT marked as signal:",
    ]
    lines += [
        "",
        "**What this means.** "
        + (
            f"The safeguard marked all {post['planted_total']} planted problems as signal, which is what we want. "
            if post["planted_signal"] == post["planted_total"]
            else f"The safeguard missed {post['planted_total'] - post['planted_signal']} planted problem(s) (listed below). "
        )
        + (
            "It marked every large quiet-period swing as noise."
            if post["quiet_big"] == post["quiet_big_noise"]
            else f"It did NOT mark {post['quiet_big'] - post['quiet_big_noise']} of the {post['quiet_big']} large quiet-period swings as noise, so it does NOT remove the false alarms that made T5 fail. "
            "Each vendor is tested alone at about 1 chance in 20, and each comparison tests about 10 vendors, so an occasional 'signal' by chance is expected. Treat a single bar as a lead to check, not as proof."
        ),
        "",
    ]
    missed = post["planted_missed"]
    lines += [f"- {m}" for m in missed] if missed else ["- none"]
    lines.append("")
    return "\n".join(lines)


def posthoc(frame: pd.DataFrame) -> dict:
    """Numbers for the safeguard section."""
    planted = frame[frame["planted"] != "-"]
    quiet = frame[frame["comparison"].str.startswith("quiet")]
    missed = planted[planted["planted_signal"] != "signal"]
    return {
        "planted_total": int(len(planted)),
        "planted_signal": int((planted["planted_signal"] == "signal").sum()),
        "planted_missed": [
            f"{r.dataset} {r.comparison} ({r.planted}, {r.planted_points:+.1f} points, {r.planted_signal})"
            for r in missed.itertuples()
        ],
        "quiet_big": int(quiet["big_parts"].sum()),
        "quiet_big_noise": int(quiet["big_parts_noise"].sum()),
        "all_big": int(frame["big_parts"].sum()),
        "all_big_noise": int(frame["big_parts_noise"].sum()),
    }


def main() -> None:
    outcome = evaluate()
    text = report(outcome)
    RESULTS_DIR.mkdir(exist_ok=True)
    (RESULTS_DIR / "delivery_eval.md").write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
