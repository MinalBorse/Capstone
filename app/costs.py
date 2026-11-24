"""
costs.py - what one AI answer cost, in US dollars.

A small file of its own so the Risk Radar does not depend on the sales assistant it came from.

THE RULE (Sprint 3, Part 5)
    1. If OpenRouter reported the real cost, use it.
    2. Otherwise, if an admin entered token prices, calculate it:
       tokens / 1,000,000 * price per million tokens
    3. Otherwise the cost is unknown (None) and only tokens are shown.
"""

from app import memory


def calculate_cost(input_tokens: int, output_tokens: int, reported: float | None) -> float | None:
    """The cost of one answer in USD, or None when it cannot be known."""
    if reported is not None:
        return round(reported, 5)
    price_in, price_out = memory.token_prices()
    if price_in is None or price_out is None:
        return None
    return round(input_tokens / 1_000_000 * price_in + output_tokens / 1_000_000 * price_out, 5)
