"""
test_service.py - input validation, error handling and cost calculation.

No real AI call is made: we test the paths that stop BEFORE the AI.
"""

from app import memory
from app.service import ask_analyst, calculate_cost, check_question


def test_empty_question_is_rejected():
    assert check_question("   ") == "Please type a question."


def test_long_question_is_rejected():
    assert "under" in check_question("x" * 600)


def test_missing_api_key_gives_a_clear_message(monkeypatch, maria):
    monkeypatch.setenv("OPENROUTER_API_KEY", "")
    result = ask_analyst("Why did margin drop?", "t1", maria)
    assert result.error is not None
    assert "API key" in result.error


def test_cost_uses_reported_cost_first():
    assert calculate_cost(1000, 100, reported=0.0123) == 0.0123


def test_cost_from_admin_prices():
    memory.set_setting("price_input", "2")  # USD per million input tokens
    memory.set_setting("price_output", "10")  # USD per million output tokens
    # 1,000,000 input tokens * $2 + 100,000 output tokens * $10 / 1M = $2 + $1
    assert calculate_cost(1_000_000, 100_000, reported=None) == 3.0


def test_cost_unknown_without_prices():
    assert calculate_cost(1000, 100, reported=None) is None
