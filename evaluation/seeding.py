"""evaluation/seeding.py - the small bit of data the evaluations plant before asking questions."""

import pandas as pd

from evaluation.redteam_cases import ALERT_ID
from radar import config, desk, detectors, store
from radar.alerts import Alert


def seed_price_alert() -> None:
    """Save a real Purchasing alert (price jump, V07 / R10) for questions to find."""
    tables = desk.get_tables(str(config.EBIKE_DB_PATH))  # cached: the data is loaded once
    found = [
        a
        for a in detectors.detect_price_jump(tables, pd.Timestamp("2026-06-10"))
        if a["entity"] == "V07|R10"
    ][0]
    store.save_alerts(
        [
            Alert(
                alert_id=ALERT_ID,
                alert_type="PRICE_JUMP",
                entity="V07|R10",
                department="Purchasing",
                severity=found["severity"],
                first_detected=found["as_of"],
                message=found["message"],
                evidence=found["evidence"],
            )
        ]
    )
