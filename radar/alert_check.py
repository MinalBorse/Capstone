# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
radar/alert_check.py - run the five daily rules over the factory data (the "check") and remember how far it got.

PLAIN CODE, NO STREAMLIT, NO AI: the Alerts page (a button) and the Admin page (a date) both call run_checks().
The check goes through the factory day by day and uses only what was known on each day ("no peeking").
"""

from datetime import date

from app import memory  # the saved settings (memory.db)
from radar import config, db, simulator, store

FIRST_DAY = "2025-10-01"  # the practice factory's first day
DEFAULT_CHECK_UNTIL = date(
    2026, 4, 30
)  # where the demo check stops unless an admin picks another day
EARLIEST_CHECK = date(2025, 10, 2)
LATEST_CHECK = date(2026, 9, 30)
SETTING_KEY = "radar_checked_until"  # remembered in memory.db, so the page can say "data up to ..."


def run_checks(end: date = DEFAULT_CHECK_UNTIL) -> tuple[int, int]:
    """Check the data from the first day up to `end`. Returns (alerts found, alerts that were new)."""
    tables = db.load_tables(config.EBIKE_DB_PATH)  # read the factory data
    found = simulator.replay(tables, FIRST_DAY, end.isoformat())  # the five rules, every day
    new = store.save_alerts(found)  # keep the alerts
    memory.set_setting(SETTING_KEY, end.isoformat())
    return len(found), new


def checked_until() -> str | None:
    """The last day the radar has checked, as YYYY-MM-DD, or None if it never ran."""
    return memory.get_setting(SETTING_KEY, "") or None
