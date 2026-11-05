"""
database.py - every connection to the company database goes through here.

Why a separate file?
    Both the agent's tools AND the "Data overview" page need the database.
    Putting the connection code in one place means:
      - the safety rule (read-only) is written once,
      - nobody can accidentally open the database in write mode.

THE SPRINT 3 CONCEPTS USED HERE
    Least privilege (harness)  -> read_only=True + LOCKED_DOWN: the agent can only
                                  READ this one database                     (Part 5)
    Guardrail, the last layer  -> even if a tricky query gets past every other
                                  check, the database itself refuses it       (Part 2)
    Errors as observations     -> tools.py turns database errors into text for
                                  the agent                                   (Part 1)

PROVEN IN THE LIVE APP (2026-11-04)
    The SQL guard missed "SELECT * FROM 'data/memory.db'", but this connection
    refused it: "Permission Error: Cannot access file ... disabled by configuration".
"""

from decimal import Decimal

import duckdb
import pandas as pd  # installed together with Streamlit

from app.config import DB_PATH


class DatabaseMissingError(RuntimeError):
    """Raised when the database file does not exist yet."""


def database_exists() -> bool:
    """True if the database file has been created (by data/seed_mini.py)."""
    return DB_PATH.exists()


# LEAST PRIVILEGE (Part 5): safety settings for every connection the agent's queries use.
#
# Lesson from the second AI review (finding R2-1 and R2-2, 2026-10-29):
# read_only=True stops queries from CHANGING data, but DuckDB can also READ
# other files with functions like read_text('.env') or sqlite_scan(...).
# A query could have shown our API keys or other users' conversations.
# These settings switch that off at the engine level:
LOCKED_DOWN = {
    "enable_external_access": False,  # no reading files or web addresses
    "autoload_known_extensions": False,  # no loading extensions (e.g. sqlite_scan)
    "autoinstall_known_extensions": False,  # no downloading extensions
    "lock_configuration": True,  # a query cannot switch these back on
}


def connect() -> duckdb.DuckDBPyConnection:
    """Open the database in READ-ONLY and LOCKED-DOWN mode.

    read_only=True     -> no query can change, delete or add data
    config=LOCKED_DOWN -> no query can read files outside this database

    Always use it with "with", so the connection is closed automatically:
        with connect() as con:
            ...
    """
    if not database_exists():
        raise DatabaseMissingError(
            "The database was not found. Create it with: uv run python data/seed_mini.py"
        )
    return duckdb.connect(str(DB_PATH), read_only=True, config=LOCKED_DOWN)


def list_table_names() -> list[str]:
    """Return the names of all tables, sorted alphabetically."""
    with connect() as con:
        rows = con.execute("SHOW TABLES").fetchall()
    # rows looks like [("customers",), ("orders",)] -> take the first item of each
    return sorted(row[0] for row in rows)


def fetch(
    sql: str, params: list | None = None, max_rows: int | None = None
) -> tuple[list[str], list[tuple]]:
    """Run a query and return (column_names, rows).

    Args:
        sql:      the SQL text. Use "?" for values, e.g. "WHERE territory = ?"
        params:   the values for the "?" placeholders (safe from SQL injection)
        max_rows: stop after this many rows (None = all rows)
    """
    with connect() as con:
        cursor = con.execute(sql, params or [])
        headers = [column[0] for column in cursor.description]
        rows = cursor.fetchall() if max_rows is None else cursor.fetchmany(max_rows)
    return headers, rows


def query_df(sql: str, params: list | None = None) -> pd.DataFrame:
    """Run a query and return the result as a pandas DataFrame (a table).

    Used by the "Data overview" page to draw charts and tables.
    """
    with connect() as con:
        return con.execute(sql, params or []).df()


def format_value(value) -> str:
    """Turn one database value into short, readable text.

    Decimal numbers get 2 decimals, so the AI sees "1124802.55"
    instead of "1124802.5499999993" (fewer tokens, easier to read).
    """
    if value is None:
        return "n/a"
    if isinstance(value, (float, Decimal)):
        return f"{value:.2f}"
    return str(value)


def rows_to_text(headers: list[str], rows: list[tuple]) -> str:
    """Format a result as a simple text table that the AI can read:

    territory | revenue | margin_pct
    Southwest | 212884.00 | 35.91
    """
    lines = [" | ".join(headers)]
    for row in rows:
        lines.append(" | ".join(format_value(value) for value in row))
    return "\n".join(lines)
