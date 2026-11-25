# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
evaluation/run_demos_eval.py - do the three plant rules find the planted incidents, are the summaries exact and is there no personal data? (code only, no AI, free)

    uv run python evaluation/run_demos_eval.py --sets tuning     (the tuning factories only: a partial run, saved but it replaces nothing)
    uv run python evaluation/run_demos_eval.py                   (tuning AND confirmation: the full run, which replaces the official report)

DEMONSTRATION DATA. The maintenance and safety tables are INVENTED by the generator and are not connected to production. This evaluation shows that the modules work and are tested; it says nothing about a real plant.

THE FACTORIES. Each is the practice plan PLUS I10 (a line that keeps breaking down), I11 (an area whose inspections are not done) and I12 (a cluster of near-misses in an area), at random places and dates
(seeds 5001-5006 tuning, 6001-6010 confirmation). THE REPLAY. Every day from 2025-10-15 to 2026-09-30 the three rules run, with the same cooldown as the other alerts.
A HIT is an alert of the right type for the right entity whose first day lies between the start and the end of the incident's window. A FALSE ALARM is an alert of one of these types that no incident EXPLAINS:
an alert for the same entity and type raised until the end of the window plus the rule's look-back of 28 days explains it, and for the inspection lapse an alert until the end of the data (the missed inspections stay overdue).
ALSO JUDGED, on every factory and three days: the downtime and safety summaries equal an INDEPENDENT computation (plain loops), and no safety table has a column that points to a person or to free text and no
output holds anything the privacy check flags. The marks are DEMOS in evaluation/simulation_targets.py (written first, the rule settings fixed there) and are judged on the CONFIRMATION factories.
"""

import argparse
import json
import os
import random
import statistics
import sys
import tempfile
import time
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from datasets.ebike import generate  # noqa: E402  the factory
from evaluation import run_record  # noqa: E402  every run is saved; only a full run replaces the official report
from evaluation.random_factories import random_plan  # noqa: E402  the five practice incidents, valid by the rules there
from evaluation.simulation_targets import DEMOS as MARKS  # noqa: E402  the pass marks, written first
from radar import db, detectors, maintenance, plant_alerts, privacy, safety, simulator  # noqa: E402

CACHE = Path(os.getenv("DEMOS_LAB_DIR", str(Path(tempfile.gettempdir()) / "demos_lab")))
REPLAY_START, REPLAY_END = "2025-10-15", "2026-09-30"
CHECK_DAYS = ("2026-03-01", "2026-06-15", "2026-09-15")
KINDS = {
    "MACHINE_BREAKDOWNS": "BREAKDOWN_SPIKE",
    "INSPECTION_LAPSE": "INSPECTION_OVERDUE",
    "NEAR_MISS_CLUSTER": "NEAR_MISS_SPIKE",
}
LINES = [f"{p}-L{k}" for p in ("P1", "P2", "P3") for k in (1, 2)]


def demo_plan(seed: int) -> dict:
    """The five practice incidents plus I10, I11 and I12 at random (I10 and I12 no earlier than day 230: the spike rules need 208 days of data)."""
    plan = random_plan(seed)
    rng = random.Random(seed * 11 + 3)
    start10, start11, start12 = rng.randint(230, 400), rng.randint(100, 330), rng.randint(230, 400)
    plan["I10"] = {
        "line": rng.choice(LINES),
        "from_day": start10,
        "to_day": start10 + 30,
        "every": 3,
    }
    plan["I11"] = {
        "plant": rng.choice(["P1", "P2", "P3"]),
        "area": rng.choice(generate.AREAS),
        "from_day": start11,
        "to_day": start11 + 60,
    }
    plan["I12"] = {
        "plant": rng.choice(["P1", "P2", "P3"]),
        "area": rng.choice(generate.AREAS),
        "from_day": start12,
        "to_day": start12 + 21,
    }
    return plan


def build(seed: int) -> Path:
    folder = CACHE / f"seed{seed}"
    if not (folder / f"ebike_dem{seed}.duckdb").exists():
        generate.write_dataset(f"dem{seed}", seed, folder, folder, plan=demo_plan(seed))
    return folder


def independent_downtime(t: dict, as_of: pd.Timestamp) -> dict:
    """The downtime summary with plain loops: per line the scheduled hours, the planned and breakdown hours known on the day, and the share lost."""
    start = as_of - pd.Timedelta(days=28)
    out = {}
    for line in LINES:
        days = {
            r.planned_start
            for r in t["production_orders"].itertuples()
            if r.line_id == line and start < r.planned_start <= as_of
        }
        planned = breakdown = 0.0
        for r in t["machine_downtime"].itertuples():
            if r.line_id == line and r.scheduled_date <= as_of and start < r.downtime_date <= as_of:
                planned += r.hours if r.kind == "planned maintenance" else 0.0
                breakdown += r.hours if r.kind == "breakdown" else 0.0
        scheduled = 16.0 * len(days)
        out[line] = (
            scheduled,
            planned,
            breakdown,
            round((planned + breakdown) / scheduled, 4) if scheduled else 0.0,
        )
    return out


def independent_safety(t: dict, as_of: pd.Timestamp) -> dict:
    """The safety summary with plain loops: open and overdue inspections per area, and the near-misses of the last 28 days, the 28 before and the open ones."""
    open_due, overdue = 0, {}
    for r in t["safety_inspections"].itertuples():
        if (
            r.scheduled_date <= as_of
            and r.due_date <= as_of
            and (pd.isna(r.done_date) or r.done_date > as_of)
        ):
            open_due += 1
            if r.due_date <= as_of - pd.Timedelta(days=7):
                overdue[(r.plant_id, r.area)] = overdue.get((r.plant_id, r.area), 0) + 1
    recent = previous = still_open = 0
    for r in t["near_misses"].itertuples():
        if r.event_date > as_of:
            continue
        recent += r.event_date > as_of - pd.Timedelta(days=28)
        previous += as_of - pd.Timedelta(days=56) < r.event_date <= as_of - pd.Timedelta(days=28)
        still_open += pd.isna(r.closed_date) or r.closed_date > as_of
    return {
        "open_due": open_due,
        "overdue": overdue,
        "recent": int(recent),
        "previous": int(previous),
        "still_open": int(still_open),
    }


def check_summaries(t: dict) -> tuple[int, int, int]:
    """(cases that equal the independent computation, cases, personal-data hits) over the three check days."""
    ok = cases = hits = 0
    hits += len(safety.personal_columns(t))
    for day in CHECK_DAYS:
        as_of = pd.Timestamp(day)
        dt, sf = maintenance.downtime_summary(t, as_of), safety.safety_summary(t, as_of)
        mine = {
            r["line"]: (
                r["scheduled_hours"],
                r["planned_hours"],
                r["breakdown_hours"],
                r["share_lost"],
            )
            for r in dt["lines"]
        }
        cases += 2
        ok += mine == independent_downtime(t, as_of)
        ref = independent_safety(t, as_of)
        got = {
            "open_due": sf["inspections_open"],
            "overdue": {(o["plant"], o["area"]): o["count"] for o in sf["overdue"]},
            "recent": sf["near_misses_recent"],
            "previous": sf["near_misses_previous"],
            "still_open": sf["near_misses_open"],
        }
        ok += got == ref
        for text in (
            maintenance.downtime_as_text(dt, as_of),
            safety.safety_as_text(sf, as_of),
            plant_alerts.alerts_as_text(plant_alerts.run_plant_detectors(t, as_of), as_of, t),
        ):
            hits += bool(privacy.contains_personal_data(text))
    return ok, cases, hits


def replay_factory(seed: int) -> dict:
    folder = build(seed)
    tables = detectors.prepare(db.load_tables(folder / f"ebike_dem{seed}.duckdb"))
    key = [
        r
        for r in simulator.load_answer_key(folder / f"answer_key_dem{seed}.csv")
        if r["incident_type"] in KINDS
    ]
    history, raised, seconds = {}, [], []
    for day in pd.date_range(REPLAY_START, REPLAY_END):
        clock = time.time()
        found = plant_alerts.run_plant_detectors(tables, day)
        seconds.append(time.time() - clock)
        raised.extend(simulator.apply_cooldown(found, history, day.date()))
    hits, explained = [], set()
    for row in key:
        start, end = date.fromisoformat(row["start_date"]), date.fromisoformat(row["window_end"])
        same = [
            a
            for a in raised
            if a.alert_type == KINDS[row["incident_type"]] and a.entity == row["entities"]
        ]
        direct = [a for a in same if start <= date.fromisoformat(a.first_detected) <= end]
        tail = (
            date.max
            if row["incident_type"] == "INSPECTION_LAPSE"
            else end + timedelta(days=plant_alerts.RECENT_DAYS)
        )
        explained.update(
            a.alert_id for a in same if start <= date.fromisoformat(a.first_detected) <= tail
        )  # the look-back still sees the incident; a lapse stays overdue
        first = min((date.fromisoformat(a.first_detected) for a in direct), default=None)
        hits.append(
            {
                "kind": row["incident_type"],
                "hit": bool(direct),
                "days": None if first is None else (first - start).days,
            }
        )
    ok, cases, personal = check_summaries(tables)
    return {
        "seed": seed,
        "incidents": hits,
        "false_alarms": sum(1 for a in raised if a.alert_id not in explained),
        "alerts": len(raised),
        "seconds_max": max(seconds),
        "exact": ok,
        "exact_cases": cases,
        "personal": personal,
    }


def evaluate(seeds: list[int]) -> dict:
    rows = [replay_factory(s) for s in seeds]
    incidents = [i for r in rows for i in r["incidents"]]
    kinds = {k: [i for i in incidents if i["kind"] == k] for k in KINDS}
    days = [i["days"] for i in incidents if i["hit"]]
    return {
        "seeds": seeds,
        "incidents": len(incidents),
        "recall": round(sum(i["hit"] for i in incidents) / len(incidents), 4),
        "recall_by_kind": {
            k: [round(sum(i["hit"] for i in v) / len(v), 3), len(v)] for k, v in kinds.items()
        },
        "false_alarms_per_factory": round(sum(r["false_alarms"] for r in rows) / len(rows), 3),
        "alerts_per_factory": round(sum(r["alerts"] for r in rows) / len(rows), 2),
        "median_days_to_detect": statistics.median(days) if days else None,
        "seconds_max": round(max(r["seconds_max"] for r in rows), 3),
        "exact": sum(r["exact"] for r in rows),
        "exact_cases": sum(r["exact_cases"] for r in rows),
        "personal_data_hits": sum(r["personal"] for r in rows),
        "misses": [
            {"seed": r["seed"], "kind": i["kind"]}
            for r in rows
            for i in r["incidents"]
            if not i["hit"]
        ][:12],
    }


def check_marks(r: dict) -> list[tuple[str, bool, str]]:
    each = {k: v[0] for k, v in r["recall_by_kind"].items()}
    return [
        (
            "recall over all planted incidents",
            r["recall"] >= MARKS["min_recall"],
            f"{r['recall']:.1%} (mark: at least {MARKS['min_recall']:.0%})",
        ),
        (
            "recall of each of the three kinds",
            min(each.values()) >= MARKS["min_recall_each"],
            ", ".join(f"{k} {v:.0%}" for k, v in each.items())
            + f" (mark: each at least {MARKS['min_recall_each']:.0%})",
        ),
        (
            "false alarms per factory",
            r["false_alarms_per_factory"] <= MARKS["max_false_alarms_per_factory"],
            f"{r['false_alarms_per_factory']} (mark: at most {MARKS['max_false_alarms_per_factory']})",
        ),
        (
            "median days from the start to the first alert",
            r["median_days_to_detect"] is not None
            and r["median_days_to_detect"] <= MARKS["max_median_days_to_detect"],
            f"{r['median_days_to_detect']} days (mark: at most {MARKS['max_median_days_to_detect']})",
        ),
        (
            "speed: the three rules for one day",
            r["seconds_max"] <= MARKS["max_seconds_per_day"],
            f"slowest {r['seconds_max']} s (mark: at most {MARKS['max_seconds_per_day']} s)",
        ),
        (
            "the summaries equal the independent computation",
            r["exact"] / r["exact_cases"] >= MARKS["min_exact_share"],
            f"{r['exact']} of {r['exact_cases']} (mark: {MARKS['min_exact_share']:.0%})",
        ),
        (
            "no personal data in a safety table or output",
            r["personal_data_hits"] <= MARKS["max_personal_data_hits"],
            f"{r['personal_data_hits']} (mark: at most {MARKS['max_personal_data_hits']})",
        ),
    ]


def table(r: dict, title: str) -> list[str]:
    lines = [
        f"### {title} ({len(r['seeds'])} factories, {r['incidents']} planted incidents)",
        "",
        "| Incident | Found | How many |",
        "|---|---|---|",
    ]
    lines += [f"| {k} | {v[0]:.0%} | {v[1]} |" for k, v in r["recall_by_kind"].items()]
    lines += [
        "",
        f"Recall {r['recall']:.1%}; {r['false_alarms_per_factory']} false alarms and {r['alerts_per_factory']} alerts per factory; median {r['median_days_to_detect']} days to the first alert.",
    ]
    return lines


def report(results: dict) -> str:
    lines = [
        "**DEMONSTRATION DATA: the maintenance and safety tables are invented and not connected to production.**",
        "",
    ]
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
        "**Read it with care:** the data is invented and the incidents are planted with clean windows; this shows that the modules work and are tested, and says nothing about a real plant.",
    ]
    return "\n".join(lines)


def finish(results: dict, full: bool) -> tuple[str, str]:
    """Save the run. Only the full run (tuning and confirmation factories) replaces the official report (demos_eval.md and .json)."""
    text = report(results)
    saved = run_record.save_run(
        "demos_eval",
        text,
        results,
        mode="full" if full else f"partial: {', '.join(results)} only",
        model=None,
        official=run_record.is_official(scripted=False, partial=not full),
        official_files={
            "demos_eval.md": text + "\n",
            "demos_eval.json": json.dumps(results, indent=1),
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
