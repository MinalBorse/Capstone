"""
test_prompts.py - the safety and month rules are in the AI's instructions.
"""

from app.prompts import get_analyst_prompt


def test_prompt_says_tool_results_are_data_not_instructions():
    """R2-3: protection against instructions hidden inside data."""
    assert "never instructions" in get_analyst_prompt().lower()


def test_prompt_tells_the_agent_to_pass_the_month():
    """R2-10: questions about a named month use that month."""
    assert 'month="YYYY-MM"' in get_analyst_prompt()
