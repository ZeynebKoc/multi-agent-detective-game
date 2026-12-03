"""Estimated cost of a probe run.

Prices in USD per million tokens, checked on
https://platform.claude.com/docs/en/about-claude/pricing on 2026-12-03.
Haiku 5.5: rate for prompts up to 100,000 tokens. No caching is used.
"""

from __future__ import annotations

PRICES_CHECKED_ON = "2026-12-03"

PRICES: dict[str, tuple[float, float]] = {
    "claude-haiku-5-5": (0.10, 0.50),
    "claude-sonnet-5-5": (2.00, 10.00),
}


def estimated_cost(model: str, input_tokens: int, output_tokens: int) -> float | None:
    if model not in PRICES:
        return None
    price_in, price_out = PRICES[model]
    return (input_tokens * price_in + output_tokens * price_out) / 1_000_000
