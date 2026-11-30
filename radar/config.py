"""
radar/config.py - every setting of the Risk Radar in ONE place.

WHY ONE PLACE (Sprint 3, Part 5: the "harness")
    A harness keeps limits and settings outside the prompt, in plain code, so
    they cannot be argued away by the AI and are easy to find and test.

HOW TO USE
    from radar.config import THRESHOLDS, EBIKE_DB_PATH
"""

import os  # to read environment variables (optional overrides)
from pathlib import Path  # file paths that work on Windows and Linux

# The project root = the folder that holds app/, radar/, data/ ...
PROJECT_ROOT = Path(__file__).resolve().parent.parent

# Where the data lives.
DATA_DIR = PROJECT_ROOT / "data"  # the data folder

# The e-bike factory database. Set RADAR_DB to use another file (e.g. the held-out set).
EBIKE_DB_PATH = Path(os.getenv("RADAR_DB", str(DATA_DIR / "ebike_dev.duckdb")))

# "Today" inside the practice factory. The data ends on 2026-09-30, so the desks use that day.
# Set RADAR_TODAY (YYYY-MM-DD) to look at an earlier day, for example 2026-03-01.
SIM_TODAY = os.getenv("RADAR_TODAY", "2026-09-30")

# A small SQLite file for the radar's own records (alerts, outbox, user departments).
RADAR_STORE_PATH = Path(os.getenv("RADAR_STORE", str(DATA_DIR / "radar.db")))
# Search by meaning over past alerts (radar/case_memory.py): the folder of the vector
# database, and which embedding model to use. "local" = the model that ships with ChromaDB,
# on this computer (no key, nothing leaves it); "stand-in" = no model (tests).
CASES_PATH = Path(os.getenv("RADAR_CASES", str(DATA_DIR / "alert_cases")))
EMBEDDINGS = os.getenv("RADAR_EMBEDDINGS", "local")

# GUESTS (radar/guests.py): looking around without a password. OFF unless RADAR_GUESTS=on,
# because an entry without a password is a real door into the app.
# At most GUEST_LIMIT guests at the same time;
# a place is given back after GUEST_IDLE_MINUTES without a click.


def is_on(value: str | None) -> bool:
    """Is a setting switched on? Anything but a clear yes means off, also a missing value."""
    return str(value or "").strip().lower() in ("on", "1", "true", "yes")


GUESTS_ON = is_on(os.getenv("RADAR_GUESTS"))  # no such line in .env = off
GUEST_LIMIT = int(os.getenv("RADAR_GUEST_LIMIT", "3"))
GUEST_IDLE_MINUTES = int(os.getenv("RADAR_GUEST_IDLE_MINUTES", "20"))

# ---------------------------------------------------------------------------
# DETECTOR THRESHOLDS (the rules, written as numbers)
# Change one number at a time and re-run the backtest (Sprint 1, Part 4:
# "change one thing at a time" so you know what helped).
# ---------------------------------------------------------------------------
THRESHOLDS = {
    # LEADTIME_DRIFT: compare the last 28 days of receipts with the 29..150 days before.
    "leadtime_recent_days": 28,  # the "recent" window
    "leadtime_baseline_days": 150,  # how far back the baseline reaches
    "leadtime_min_recent": 2,  # at least this many recent receipts
    "leadtime_min_baseline": 4,  # at least this many baseline receipts
    "leadtime_rise_days": 4.0,  # alert if the average lead time rose by this many days
    "leadtime_urgent_days": 7.0,  # urgent if it rose by this many days
    # SCRAP_SPIKE: compare the last 7 days with the 90 days before.
    "scrap_recent_days": 7,  # the "recent" window
    "scrap_baseline_days": 90,  # the baseline window
    "scrap_min_rise": 0.02,  # at least 2 percentage points higher than normal
    "scrap_sigma": 4.0,  # and at least this many standard errors higher
    "scrap_min_orders": 4,  # at least this many recent orders
    # STOCK_COVER_BREACH: stock below half the safety stock on 4 days in a row.
    # TUNING NOTE: this was 3. On the DEV data, 3 gave three short false alarms (1 to 2 days);
    # 4 removes them. The held-out dataset was not looked at when this was decided.
    "stock_breach_ratio": 0.5,  # stock / safety stock below this = breach
    "stock_breach_days": 4,  # for this many days in a row
    # PRICE_JUMP: the last 2 purchase prices against the median of earlier ones.
    "price_jump_pct": 0.08,  # alert if 8% higher
    "price_baseline_days": 150,  # how far back the baseline reaches
    "price_min_baseline": 4,  # at least this many baseline purchase orders
    # MASTER_DATA_LEADTIME_GAP: a new planned lead time far below the real one.
    "master_gap_ratio": 0.5,  # new planned lead time < 50% of the real median
    "master_actual_receipts": 10,  # real median is taken from the last 10 receipts
}

# The same alert (same type and entity) is not repeated within this many days.
ALERT_COOLDOWN_DAYS = 30

# ---------------------------------------------------------------------------
# SAFETY LIMITS FOR THE AGENT (Sprint 3, Part 5: iteration limits, doom loops)
# ---------------------------------------------------------------------------
MAX_AGENT_STEPS = 12  # the agent may take at most this many steps per question
DOOM_LOOP_REPEATS = 3  # 3 identical tool calls in a row = a loop: stop it
MAX_SCENARIOS = 10  # the state keeps the last 10 what-if scenarios
MAX_SQL_ROWS = 50  # a query returns at most this many rows
MAX_QUESTION_CHARS = 500  # longer questions are refused

# OPTIONAL: summarise a long conversation (Sprint 3, the built-in SummarizationMiddleware).
# 0 = OFF, which is the default. Why off: a summary can drop numbers, and then the number
# check will (correctly) flag a later answer that quotes them again.
# Switch it on for long sessions: RADAR_SUMMARY_TOKENS=4000 in .env (summarise when the
# history passes about 4000 tokens).
SUMMARY_TRIGGER_TOKENS = int(os.getenv("RADAR_SUMMARY_TOKENS", "0"))
SUMMARY_KEEP_MESSAGES = 6  # the newest messages are always kept word for word

# Alert emails go to the data steward of the department that owns the alert.
DEPARTMENT_EMAILS = {  # made-up addresses on the reserved .test domain
    "Purchasing": "purchasing.steward@example.test",
    "Production": "production.steward@example.test",
    "Logistics": "logistics.steward@example.test",
}
