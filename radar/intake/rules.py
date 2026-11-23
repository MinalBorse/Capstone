# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
radar/intake/rules.py - run the radar's rules on the uploaded purchase orders.

ONLY TWO OF THE FIVE RULES CAN RUN on a purchase-order file (the other three need production orders,
stock levels or a master data change log, which a purchase-order export does not contain):
    PRICE_JUMP       needs vendor, material, order date, price
    LEADTIME_DRIFT   needs vendor, material, order date, goods receipt date
This is plain code, exactly the rules of radar/detectors.py, replayed day by day like the backtest.
"""

import hashlib  # a short fingerprint of the file

import pandas as pd

from radar import detectors
from radar.alerts import Alert, apply_cooldown
from radar.intake.load import empty_tables

WARM_UP_DAYS = 60  # the rules need some history before they can judge
REPLAY_STEP_DAYS = 1  # check every day (the same as the backtest). Tests that only test the WORKFLOW use a coarser step to run faster


def upload_tag(raw: bytes) -> str:
    """A short, stable name for an uploaded file: the same file always gets the same tag."""
    return "UPLOAD-" + hashlib.sha256(raw).hexdigest()[:8]


def run_po_rules(po: pd.DataFrame, tag: str) -> tuple[list[Alert], list[str]]:
    """Replay the runnable rules over the file's date range. Returns (alerts, names of the rules that ran)."""
    tables = detectors.prepare(
        {"purchase_orders": po, **empty_tables()}
    )  # same cleaning as the factory data
    rules = [detectors.detect_price_jump]
    if po["goods_receipt_date"].notna().any():  # lead time needs receipt dates
        rules.append(detectors.detect_leadtime_drift)
    start = po["order_date"].min() + pd.Timedelta(days=WARM_UP_DAYS)
    end = max(
        po["order_date"].max(),
        po["goods_receipt_date"].max()
        if po["goods_receipt_date"].notna().any()
        else po["order_date"].max(),
    )
    history, raised = {}, []
    for day in pd.date_range(
        start, end, freq=f"{REPLAY_STEP_DAYS}D"
    ):  # day by day, knowing only what was known that day
        found = []
        for rule in rules:
            found.extend(rule(tables, day))
        raised.extend(apply_cooldown(found, history, day.date()))
    tagged = [
        a.model_copy(
            update={"alert_id": f"{tag}:{a.alert_id}", "evidence": {**a.evidence, "source": tag}}
        )
        for a in raised
    ]
    return tagged, [rule.__name__.replace("detect_", "") for rule in rules]
