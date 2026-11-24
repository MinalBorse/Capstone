"""
database.py - two small helpers the Risk Radar shares with the Sprint 3 code it grew from.

THE SPRINT 3 CONCEPTS USED HERE
    Least privilege (harness)  -> LOCKED_DOWN: every connection the AI's queries use is READ-ONLY
                                  and cannot read files or load extensions               (Part 5)
    Errors as observations     -> rows_to_text() gives the AI a plain text table to read   (Part 1)

PROVEN IN THE LIVE APP (2026-11-04)
    The SQL guard missed "SELECT * FROM 'data/memory.db'", but a connection with these settings
    refused it: "Permission Error: Cannot access file ... disabled by configuration".
"""

from decimal import Decimal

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
