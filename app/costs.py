"""
costs.py - what one AI answer cost, in US dollars.

A small file of its own so the Risk Radar does not depend on the sales assistant it came from.

THE RULE (Sprint 3, Part 5)
    1. If OpenRouter reported the real cost, use it.
       (A reported cost of ZERO is treated as not reported.)
    2. Otherwise, if an admin entered token prices, calculate it:
       tokens / 1,000,000 * price per million tokens
    3. Otherwise the cost is unknown (None) and only tokens are shown.
"""

from app import memory


def calculate_cost(input_tokens: int, output_tokens: int, reported: float | None) -> float | None:
    """The cost of one answer in USD, or None when it cannot be known."""
    if reported:  # a real, reported cost
        return round(reported, 6)
    # No cost was reported, or the provider reported ZERO. A zero for an answer that used
    # tokens means "not reported", not "free": the app used to show an impossible $0.0000
    # for real model calls (found on 2026-11-24, fixed on 2026-11-27).
    price_in, price_out = memory.token_prices()
    if price_in is None or price_out is None:
        return None
    return round(input_tokens / 1_000_000 * price_in + output_tokens / 1_000_000 * price_out, 6)


def format_cost(cost: float | None) -> str:
    """The cost as a person reads it: unknown is said in words, a tiny cost is not shown as zero."""
    if cost is None:
        return "cost not reported"
    if 0 < cost < 0.0001:
        return "less than $0.0001"
    return f"${cost:.4f}"
