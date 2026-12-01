# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
evaluation/throwaway.py - an evaluation works on throwaway records, never on the app's own

WHY: an evaluation asks the assistant dozens of questions. Every question writes to the audit log, every hand-off of the team is
logged, and every answer's cost is added to the usage figures. Two runners (the team test and the AI judge) did this on the app's
OWN records, so the author's audit log showed 120 hand-offs that no person had made (seen on 2026-12-01).

WHAT IT DOES: it points the radar's records and the usage figures at empty files in a temporary folder, and puts the alerts of the
standard check into them, so a question about the alerts finds the same alerts on every computer, whatever was done in the app.
"""

import tempfile
from datetime import date
from pathlib import Path

from app import memory
from radar import alert_check, config, db, simulator, store


def use_throwaway_records(check_until: date = alert_check.DEFAULT_CHECK_UNTIL) -> Path:
    """From now on in this process, the radar writes to a throwaway copy. Returns the folder.

    The alerts are those of the standard check (the practice year up to `check_until`), worked out here by the same plain code
    as in the app. The app's own 'checked up to' setting is NOT touched: that would change what its Alerts page says.
    """
    folder = Path(tempfile.mkdtemp(prefix="radar-eval-"))
    config.RADAR_STORE_PATH = (
        folder / "radar.db"
    )  # alerts, the audit log, approvals, notes, ratings, rules
    memory.MEMORY_DB_PATH = folder / "memory.db"  # the usage and cost figures of the Admin page
    tables = db.load_tables(config.EBIKE_DB_PATH)  # the factory data itself is only read
    store.save_alerts(simulator.replay(tables, alert_check.FIRST_DAY, check_until.isoformat()))
    return folder
