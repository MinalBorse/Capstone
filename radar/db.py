"""
radar/db.py - read-only access to the e-bike factory database.

WHAT THIS FILE DOES
    1. connect()     opens the database READ-ONLY and LOCKED DOWN
    2. load_tables() reads every table into a pandas DataFrame (for the detectors)
    3. run_query()   runs one SELECT and returns a small text table (for the AI)

WHY A SEPARATE FILE FROM app/database.py
    app/database.py is tied to the bike-sales dataset (it reads one fixed path).
    The radar needs to open ANOTHER database file (dev or held-out), so it gets
    its own small module. It REUSES the same lock settings (LOCKED_DOWN) and the
    same text formatting, so the security rules are written only once.

THE SPRINT 3 IDEA (Part 5, "harness"): least privilege.
    The AI can never change data or read files: the door is locked in code.
"""

from pathlib import Path  # file paths

import duckdb  # the database engine
import pandas as pd  # tables in memory

from app.database import LOCKED_DOWN, rows_to_text  # reuse the lock and the text format
from radar.config import EBIKE_DB_PATH, MAX_SQL_ROWS  # settings


def connect(db_path: Path | None = None) -> duckdb.DuckDBPyConnection:
    """Open the e-bike database READ-ONLY and LOCKED DOWN.

    read_only=True     -> no query can change, delete or add data
    config=LOCKED_DOWN -> no query can read files or load extensions
    """
    path = db_path or EBIKE_DB_PATH  # use the given file, or the default one
    return duckdb.connect(str(path), read_only=True, config=LOCKED_DOWN)  # the locked door


def table_names(db_path: Path | None = None) -> list[str]:
    """The names of all tables in the database, sorted."""
    con = connect(db_path)  # open
    try:
        rows = con.execute("SHOW TABLES").fetchall()  # one row per table
    finally:
        con.close()  # always close the door behind us
    return sorted(row[0] for row in rows)  # just the names


def load_tables(db_path: Path | None = None) -> dict[str, pd.DataFrame]:
    """Read every table into a DataFrame. The detectors work on these."""
    con = connect(db_path)  # open
    try:
        tables = {}  # name -> DataFrame
        for name in table_names(db_path):  # every table
            tables[name] = con.execute(
                f"SELECT * FROM {name}"
            ).df()  # name comes from SHOW TABLES, not from a user
    finally:
        con.close()
    return tables


def run_query(sql: str, db_path: Path | None = None) -> tuple[list[str], list[tuple]]:
    """Run one query. Returns (column names, rows), at most MAX_SQL_ROWS + 1 rows."""
    con = connect(db_path)  # open read-only
    try:
        cursor = con.execute(sql)  # run the query
        headers = [col[0] for col in cursor.description]  # column names
        rows = cursor.fetchmany(MAX_SQL_ROWS + 1)  # one extra row, to know if it was cut
    finally:
        con.close()
    return headers, rows


def query_to_text(sql: str, db_path: Path | None = None) -> str:
    """Run a query and return a short text table (what the AI reads)."""
    cleaned = sql.strip().rstrip(";")  # remove spaces and a final semicolon
    if not cleaned.lower().startswith(("select", "with")):  # only reading is allowed
        return "ERROR: only read-only SELECT queries are allowed."
    try:
        headers, rows = run_query(cleaned, db_path)  # run it
    except duckdb.Error as error:  # a typo in the SQL, an unknown column, ...
        return f"ERROR: {error}. Check table and column names."  # an observation the AI can fix
    if not rows:  # nothing found
        return "Query returned no rows. Check your filters (dates, spelling of names)."
    text = rows_to_text(headers, rows[:MAX_SQL_ROWS])  # build the text table
    if len(rows) > MAX_SQL_ROWS:  # we cut the result
        text += f"\n(showing first {MAX_SQL_ROWS} rows; aggregate with GROUP BY or add LIMIT)"
    return text
