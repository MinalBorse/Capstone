"""
radar/alerts.py - what an alert IS, and when we are allowed to raise it.

THE ALERT IS STRUCTURED OUTPUT (Sprint 1, Part 3)
    Instead of free text, an alert has fixed fields with fixed allowed values.
    Pydantic checks them. A wrong value (say severity="banana") is rejected
    with a clear error. That makes alerts safe to store, count, test and email.

THE COOLDOWN
    A rule can fire every day for the same problem. Nobody wants 60 identical
    emails. Rule: the same alert (same type AND same entity) is raised again
    only after ALERT_COOLDOWN_DAYS. (Sprint 3, Part 4 names "scalability" and
    "dependency on human availability" as HITL risks: an alert flood is the
    way people stop reading alerts.)
"""

from datetime import date, timedelta  # real dates
from typing import Literal  # "only these values are allowed"

from pydantic import BaseModel, Field  # Pydantic = the schema layer (Sprint 3, Part 5)

from radar.config import ALERT_COOLDOWN_DAYS  # the cooldown length


class Alert(BaseModel):
    """One risk alert. Every field has a type; Pydantic enforces it."""

    alert_id: str  # a stable name, e.g. "PRICE_JUMP:V07|R10:2026-06-04"
    alert_type: Literal[  # only the eleven known kinds are allowed (the last six: logistics, plant)
        "LEADTIME_DRIFT",
        "SCRAP_SPIKE",
        "STOCK_COVER_BREACH",
        "PRICE_JUMP",
        "MASTER_DATA_LEADTIME_GAP",
        "CARRIER_DELAY",
        "FREIGHT_COST_JUMP",
        "BACKLOG_AGE",
        "BREAKDOWN_SPIKE",
        "INSPECTION_OVERDUE",
        "NEAR_MISS_SPIKE",
    ]
    entity: str  # what it is about, e.g. "V07|R10"
    department: Literal["Purchasing", "Production", "Logistics"]  # who owns it
    severity: Literal["warn", "urgent"]  # how bad
    first_detected: str  # the day it was first found (YYYY-MM-DD)
    message: str = Field(max_length=300)  # one plain sentence, not an essay
    evidence: dict  # the numbers behind it
    status: Literal["new", "approved", "sent", "rejected"] = "new"  # where it is in the workflow


def make_alert_id(alert_type: str, entity: str, day: str) -> str:
    """A stable id: the same problem on the same first day always gets the same id."""
    return f"{alert_type}:{entity}:{day}"


def apply_cooldown(found_today: list, history: dict, today: date) -> list:
    """Keep only the alerts we are allowed to raise today.

    found_today: dictionaries made by the detectors
    history:     (alert_type, entity) -> the last day we raised it. We UPDATE it.
    Returns a list of Alert objects.
    """
    raised = []  # the alerts we really raise
    for item in found_today:  # every candidate from the rules
        key = (item["alert_type"], item["entity"])  # what makes two alerts "the same"
        last = history.get(key)  # when did we last raise it?
        if last is not None and today - last < timedelta(days=ALERT_COOLDOWN_DAYS):
            continue  # too soon: skip it
        history[key] = today  # remember that we raise it now
        raised.append(
            Alert(
                alert_id=make_alert_id(item["alert_type"], item["entity"], item["as_of"]),
                alert_type=item["alert_type"],
                entity=item["entity"],
                department=item["department"],
                severity=item["severity"],
                first_detected=item["as_of"],
                message=item["message"][:300],
                evidence=item["evidence"],
            )
        )  # build the checked object
    return raised
