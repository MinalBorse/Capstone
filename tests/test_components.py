"""
test_components.py - the helper that finds tables inside tool results.
"""

from app.ui.components import split_table


def test_pipe_text_becomes_a_table():
    before, table, after = split_table("territory | margin_pct\nSouthwest | 35.91\nGermany | 42.60")
    assert list(table.columns) == ["territory", "margin_pct"]
    assert table.iloc[0]["territory"] == "Southwest"
    assert (before, after) == ("", "")


def test_text_around_the_table_is_kept():
    text = "Comparison by territory.\nSorted by margin change.\na | b\n1 | 2\n\nTip: drill down."
    before, table, after = split_table(text)
    assert before == "Comparison by territory.\nSorted by margin change."
    assert len(table) == 1
    assert after == "Tip: drill down."


def test_normal_text_stays_text():
    assert split_table("Tables: customers, orders")[1] is None
    assert split_table("ERROR: only read-only SELECT queries are allowed.")[1] is None


def test_uneven_rows_stay_text():
    assert split_table("a | b\n1 | 2 | 3")[1] is None
