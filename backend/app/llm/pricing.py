"""Estimated LLM prices for budget tracking.

USD per 1M tokens: (input, cached input, output). These are public list prices
as remembered for 2025 and may be outdated - verify on the provider's pricing
page. Token counts are exact; costs are estimates. Unknown models -> None.
"""

from __future__ import annotations

import re

PRICES_PER_MTOK: dict[str, tuple[float, float, float]] = {
    "gpt-4.1": (2.00, 0.50, 8.00),
    "gpt-4.1-mini": (0.40, 0.10, 1.60),
    "gpt-4.1-nano": (0.10, 0.025, 0.40),
    "gpt-4o": (2.50, 1.25, 10.00),
    "gpt-4o-mini": (0.15, 0.075, 0.60),
}

_DATE_SUFFIX = re.compile(r"-\d{4}-\d{2}-\d{2}$")


def price_for(model: str) -> tuple[float, float, float] | None:
    return PRICES_PER_MTOK.get(model) or PRICES_PER_MTOK.get(_DATE_SUFFIX.sub("", model))


def estimate_cost(
    model: str, input_tokens: int, cached_tokens: int, output_tokens: int
) -> float | None:
    price = price_for(model)
    if price is None:
        return None
    fresh_in, cached_in, out = price
    uncached = max(0, input_tokens - cached_tokens)
    return (uncached * fresh_in + cached_tokens * cached_in + output_tokens * out) / 1_000_000
