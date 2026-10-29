"""
test_tools.py - checks that the agent's tools behave correctly.

These tests do NOT call the AI. They call the plain _impl functions
directly, so they are fast, free and always give the same result.

Run all tests with:   uv run pytest
"""

from app.tools import (
    compare_segments_impl,
    describe_table_impl,
    list_tables_impl,
    run_sql_impl,
)


def test_list_tables_shows_all_four_tables():
    text = list_tables_impl()
    for table in ["customers", "order_items", "orders", "products"]:
        assert table in text


def test_describe_table_helps_with_typos():
    # A wrong name must return a helpful error, not crash.
    text = describe_table_impl("ordrs")
    assert text.startswith("ERROR")
    assert "orders" in text  # the message lists the real table names


def test_describe_table_shows_columns_and_samples():
    text = describe_table_impl("products")
    assert "unit_cost" in text
    assert "Sample rows" in text


def test_run_sql_refuses_changes():
    # Safety: anything that is not SELECT/WITH is refused.
    assert run_sql_impl("DELETE FROM orders").startswith("ERROR")
    assert run_sql_impl("DROP TABLE customers").startswith("ERROR")


def test_run_sql_returns_errors_as_text():
    # SQL mistakes come back as text the agent can read.
    text = run_sql_impl("SELECT no_such_column FROM orders")
    assert text.startswith("ERROR")


def test_run_sql_limits_rows():
    text = run_sql_impl("SELECT * FROM order_items")
    assert "showing first" in text


def test_compare_segments_rejects_unknown_dimension():
    assert compare_segments_impl("colour").startswith("ERROR")


def test_compare_segments_finds_the_planted_problem():
    # The seed script plants heavy discounts in Southwest last month.
    # Sorted by margin change, Southwest must come first.
    text = compare_segments_impl("territory")
    first_data_line = text.splitlines()[3]  # lines 0-1: title, 2: column names
    assert first_data_line.startswith("Southwest")


# ----- Fixes from the second AI review (2026-10-29) ---------------------------
FILE_ATTACKS = [
    "SELECT * FROM read_text('.env')",
    "SELECT * FROM read_csv('data/anything.csv')",
    "SELECT * FROM sqlite_scan('data/memory.db', 'users')",
    "SELECT * FROM glob('data/*')",
]


def test_file_reading_queries_are_refused():
    """R2-1 and R2-2: queries that read files or other databases never return data."""
    for query in FILE_ATTACKS:
        assert run_sql_impl(query).startswith("ERROR"), query


def test_database_itself_blocks_file_access_even_without_the_guard():
    """Defence in depth: the locked-down connection blocks it on its own."""
    import duckdb
    import pytest

    from app.database import fetch

    for query in FILE_ATTACKS:
        with pytest.raises(duckdb.Error):
            fetch(query)


def test_queries_cannot_unlock_the_database():
    import duckdb
    import pytest

    from app.database import fetch

    with pytest.raises(duckdb.Error):
        fetch("SET enable_external_access = true")


def test_compare_segments_can_use_a_named_month():
    """R2-10: a question about a specific month gets that month."""
    from app.analytics import get_periods

    month = f"{get_periods().previous_start:%Y-%m}"
    text = compare_segments_impl("territory", month=month)
    assert get_periods().previous_start.strftime("%B %Y") in text.splitlines()[0]


def test_compare_segments_refuses_bad_or_unfinished_months():
    assert compare_segments_impl("territory", month="March").startswith("ERROR")
    from datetime import date

    assert "not finished" in compare_segments_impl("territory", month=f"{date.today():%Y-%m}")
