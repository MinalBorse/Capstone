"""
test_analytics.py - checks the fixed business calculations.
"""

from datetime import date

import pytest

from app.analytics import compare_segments, get_periods, periods_for_month


def test_periods_cross_the_year_boundary():
    # On 15 January 2027, "last month" is December 2026,
    # and the month before is November 2026.
    periods = get_periods(date(2027, 1, 15))
    assert periods.last_start == date(2026, 12, 1)
    assert periods.previous_start == date(2026, 11, 1)
    assert periods.this_month_start == date(2027, 1, 1)


def test_southwest_margin_drops_much_more_than_total():
    result = compare_segments("territory")
    southwest = result.rows[0]
    assert southwest["segment"] == "Southwest"
    # Its margin fell much more than the company total
    assert southwest["margin_change_pts"] < result.total["margin_change_pts"] - 3
    # ...because its discount rate went up a lot
    assert southwest["discount_change_pts"] > 5


def test_drill_down_inside_one_territory():
    result = compare_segments("customer", territory="Southwest")
    assert all(row["segment"].startswith("Southwest") for row in result.rows)


def test_periods_for_a_named_month():
    periods = periods_for_month("2026-03", today=date(2026, 10, 29))
    assert periods.last_start == date(2026, 3, 1)
    assert periods.previous_start == date(2026, 2, 1)
    assert periods.this_month_start == date(2026, 4, 1)
    # December -> the period ends on 1 January of the next year
    assert periods_for_month("2025-12", today=date(2026, 10, 29)).this_month_start == date(
        2026, 1, 1
    )


@pytest.mark.parametrize("bad", ["March", "2026-13", "26-3", ""])
def test_wrong_month_text_is_refused(bad):
    with pytest.raises(ValueError):
        periods_for_month(bad, today=date(2026, 10, 29))


def test_unfinished_month_is_refused():
    with pytest.raises(ValueError, match="not finished"):
        periods_for_month("2026-10", today=date(2026, 10, 29))


def test_margin_bridge_adds_up_and_finds_the_planted_problem():
    """The bridge's parts add up to the total change, and Southwest is the biggest drop."""
    from app.analytics import margin_bridge

    result = compare_segments("territory")
    bridge = margin_bridge(result)
    assert bridge[-1]["segment"] == "Sales mix"
    assert abs(sum(b["effect_pts"] for b in bridge) - result.total["margin_change_pts"]) < 0.02
    assert bridge[0]["segment"] == "Southwest"
