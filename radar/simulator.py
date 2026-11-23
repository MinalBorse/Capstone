# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
radar/simulator.py - replay the past day by day, and score the alerts.

WHY THIS FILE EXISTS (Sprint 1, Part 4: evaluation)
    "It seems to work" is not evidence. We KNOW what was planted (the answer
    key), so we can MEASURE:
        recall            how many planted incidents did we catch?
        precision         how many of our alerts were explained by a real cause?
        false alarms      alerts nobody can explain (including in the clean period)
        time to detect    how many days after the problem started did we alert?
    The course says to set targets BEFORE looking at results, and to change one
    thing at a time. The targets live in evaluation/radar_targets.py.

TIME-LAPSE
    replay() pretends to be every day of the past year: it runs the five rules
    with only the data known that day, so the factory "plays back" as if live.

SCORING RULES (written down so they cannot be bent afterwards)
    DIRECT HIT      an alert of the expected type, about one of the incident's
                    entities, first raised inside the incident's window.
    DOWNSTREAM      a "stock low" alert on a stock the incident emptied (e.g. a slow
                    vendor empties its material). A real consequence, so NOT a
                    false alarm. Counted as explained, but NOT as a direct hit.
    REMINDER        the SAME problem (same type and entity) raised again after the cooldown,
                    because it is still there. Explained, but counted separately so it cannot
                    flatter the precision.
    UNEXPLAINED     every other alert. These are the false alarms.
"""

import csv  # to read the answer key
from datetime import date  # real dates

import pandas as pd  # tables

from radar import detectors  # the five rules
from radar.alerts import Alert, apply_cooldown  # alert objects + cooldown


def replay(tables: dict, start: str, end: str) -> list[Alert]:
    """Run the rules for every day from start to end. Return the alerts raised.

    tables: the DataFrames from db.load_tables()
    start, end: "YYYY-MM-DD"
    """
    prepared = detectors.prepare(tables)  # clean the data once
    history = {}  # (type, entity) -> last day we raised it (for the cooldown)
    raised = []  # all alerts raised during the replay
    for day in pd.date_range(start, end):  # one iteration per calendar day
        found = detectors.run_all_detectors(prepared, day)  # what the rules see today
        raised.extend(apply_cooldown(found, history, day.date()))  # keep only allowed ones
    return raised


def load_answer_key(path) -> list[dict]:
    """Read the answer key csv into a list of dictionaries."""
    with open(path, newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))  # one dictionary per incident


def explaining_incident(alert: Alert, key_rows: list[dict]):
    """Return the answer-key row that explains this alert (directly or downstream), else None."""
    day = date.fromisoformat(alert.first_detected)  # when the alert was first raised
    for row in key_rows:  # look at every planted incident
        start = date.fromisoformat(row["start_date"])
        window_end = date.fromisoformat(row["window_end"])
        key_tokens = set(row["entities"].split(";"))
        if (
            alert.alert_type == row["expected_alert_type"]
            and set(alert.entity.split("|")) <= key_tokens
            and start <= day <= window_end
        ):
            return row  # a direct hit
        if (
            row["effect_alert_type"]
            and alert.alert_type == row["effect_alert_type"]
            and alert.entity in row["effect_entities"].split(";")
            and day >= start
        ):
            return row  # a downstream effect
    return None  # nothing explains it


def _tokens(entity: str) -> set:
    """'P3|R15' -> {'P3', 'R15'}"""
    return set(entity.split("|"))


def score(alerts: list[Alert], key_rows: list[dict]) -> dict:
    """Compare the alerts with the answer key and return all the numbers."""
    incidents = []  # one result per planted incident
    explained = set()  # alert ids that a real cause explains
    first_incident_start = min(
        date.fromisoformat(r["start_date"]) for r in key_rows
    )  # clean window ends here
    for row in key_rows:  # every planted incident
        start = date.fromisoformat(row["start_date"])
        window_end = date.fromisoformat(row["window_end"])
        key_tokens = set(row["entities"].split(";"))  # the entities of this incident
        direct = [
            a
            for a in alerts  # alerts that hit it directly
            if a.alert_type == row["expected_alert_type"]
            and _tokens(a.entity) <= key_tokens
            and start <= date.fromisoformat(a.first_detected) <= window_end
        ]
        downstream = []  # real consequences of the incident
        if row["effect_alert_type"]:
            effect_entities = set(row["effect_entities"].split(";"))
            downstream = [
                a
                for a in alerts
                if a.alert_type == row["effect_alert_type"]
                and a.entity in effect_entities
                and date.fromisoformat(a.first_detected) >= start
            ]
        explained.update(a.alert_id for a in direct + downstream)  # all of these are "explained"
        first = min(
            (date.fromisoformat(a.first_detected) for a in direct), default=None
        )  # earliest hit
        incidents.append(
            {
                "incident_id": row["incident_id"],
                "type": row["incident_type"],
                "start": row["start_date"],
                "detected": bool(direct),
                "first_alert": None if first is None else first.isoformat(),
                "days_to_detect": None if first is None else (first - start).days,
                "direct_alerts": len(direct),
                "downstream_alerts": len(downstream),
            }
        )
    explained_keys = {}  # (type, entity) -> the first day a REAL cause explained it
    for a in sorted(alerts, key=lambda x: x.first_detected):  # oldest first
        if a.alert_id in explained:
            explained_keys.setdefault((a.alert_type, a.entity), a.first_detected)
    reminders = [
        a
        for a in alerts
        if a.alert_id not in explained  # raised again later for a known problem
        and (a.alert_type, a.entity) in explained_keys
        and a.first_detected > explained_keys[(a.alert_type, a.entity)]
    ]
    reminder_ids = {a.alert_id for a in reminders}
    unexplained = [
        a for a in alerts if a.alert_id not in explained and a.alert_id not in reminder_ids
    ]  # false alarms
    clean_false = [
        a for a in unexplained if date.fromisoformat(a.first_detected) < first_incident_start
    ]
    detected = sum(1 for i in incidents if i["detected"])  # how many incidents were caught
    return {
        "incidents": incidents,
        "incidents_detected": detected,
        "incidents_total": len(incidents),
        "recall": detected / len(incidents),  # caught / planted
        "alerts_total": len(alerts),
        "alerts_explained": len(alerts) - len(unexplained) - len(reminders),  # direct + downstream
        "alerts_reminders": len(reminders),
        "precision": (len(alerts) - len(unexplained)) / len(alerts)
        if alerts
        else 0.0,  # explained + reminders
        "precision_without_reminders": (
            (len(alerts) - len(unexplained) - len(reminders)) / (len(alerts) - len(reminders))
        )
        if len(alerts) > len(reminders)
        else 0.0,
        "false_alarms": len(unexplained),
        "false_alarms_in_clean_window": len(clean_false),
        "unexplained_alerts": [{"alert_id": a.alert_id, "message": a.message} for a in unexplained],
    }


def report_as_markdown(name: str, result: dict) -> str:
    """Turn a score dictionary into a small markdown report (for the README and docs)."""
    lines = [
        f"### Backtest: {name}",
        "",
        f"- Incidents detected: **{result['incidents_detected']} of {result['incidents_total']}** "
        f"(recall {result['recall']:.0%})",
        f"- Alerts raised: {result['alerts_total']} = {result['alerts_explained']} explained (direct or downstream) "
        f"+ {result['alerts_reminders']} reminders + {result['false_alarms']} unexplained",
        f"- Precision: **{result['precision']:.0%}** with reminders, "
        f"**{result['precision_without_reminders']:.0%}** without reminders",
        f"- False alarms: {result['false_alarms']} (in the clean window: {result['false_alarms_in_clean_window']})",
        "",
        "| Incident | Type | Started | First alert | Days to detect |",
        "|---|---|---|---|---|",
    ]
    for inc in result["incidents"]:  # one table row per incident
        lines.append(
            f"| {inc['incident_id']} | {inc['type']} | {inc['start']} | "
            f"{inc['first_alert'] or 'MISSED'} | {inc['days_to_detect'] if inc['days_to_detect'] is not None else '-'} |"
        )
    return "\n".join(lines)
