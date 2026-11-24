"""test_costs.py - the cost of one answer (moved here from the old sales-assistant tests)."""

from app import memory
from app.costs import calculate_cost


def test_cost_uses_reported_cost_first():
    assert calculate_cost(1000, 100, reported=0.0123) == 0.0123


def test_cost_from_admin_prices():
    memory.set_setting("price_input", "2")  # USD per million input tokens
    memory.set_setting("price_output", "10")  # USD per million output tokens
    # 1,000,000 input tokens * $2 + 100,000 output tokens * $10 / 1M = $2 + $1
    assert calculate_cost(1_000_000, 100_000, reported=None) == 3.0


def test_cost_unknown_without_prices():
    assert calculate_cost(1000, 100, reported=None) is None
