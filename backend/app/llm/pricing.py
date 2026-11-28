"""OpenAI standard list prices for cost estimates.

Checked 2026-11-28: https://developers.openai.com/api/docs/pricing
Text and Realtime rates are USD per 1M tokens; transcription rates are
approximate USD per audio minute. Prices and discounts may change. These tables
do not capture usage: callers must supply actual token counts or duration.
"""

from __future__ import annotations

import math
import re

PRICES_PER_MTOK: dict[str, tuple[float, float, float]] = {
    "gpt-4.1": (2.00, 0.50, 8.00),
    "gpt-4.1-mini": (0.40, 0.10, 1.60),
    "gpt-4.1-nano": (0.10, 0.025, 0.40),
    "gpt-4o": (2.50, 1.25, 10.00),
    "gpt-4o-mini": (0.15, 0.075, 0.60),
}

# Published as an estimated cost per audio minute, not as a token rate.
TRANSCRIPTION_ESTIMATED_USD_PER_MINUTE: dict[str, float] = {
    "gpt-transcribe": 0.0045,
}

# Each triple is (input, cached input, output), USD per million tokens. The
# current voice flow uses text input and audio output.
REALTIME_PRICES_PER_MTOK: dict[str, dict[str, tuple[float, float, float]]] = {
    "gpt-realtime-2.1-mini": {
        "text": (0.60, 0.06, 2.40),
        "audio": (10.00, 0.30, 20.00),
    },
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


def estimate_transcription_cost(model: str, duration_seconds: float) -> float | None:
    """Approximate file-transcription cost from measured audio duration."""
    if not math.isfinite(duration_seconds) or duration_seconds < 0:
        raise ValueError("duration_seconds must be finite and non-negative")
    price = TRANSCRIPTION_ESTIMATED_USD_PER_MINUTE.get(model)
    return None if price is None else duration_seconds / 60 * price


def estimate_realtime_cost(
    model: str, *, input_text: int, cached_text: int, output_text: int,
    input_audio: int, cached_audio: int, output_audio: int,
) -> float | None:
    """Estimate Realtime cost from provider-reported modality token counts.

    Cached tokens are included in input counts. All six values must be supplied:
    do not replace an unavailable modality breakdown with zero.
    """
    counts = (input_text, cached_text, output_text, input_audio, cached_audio, output_audio)
    if any(not isinstance(n, int) or isinstance(n, bool) or n < 0 for n in counts):
        raise ValueError("token counts must be non-negative integers")
    if cached_text > input_text or cached_audio > input_audio:
        raise ValueError("cached tokens cannot exceed input tokens")
    price = REALTIME_PRICES_PER_MTOK.get(model)
    if price is None:
        return None
    text_in, text_cached, text_out = price["text"]
    audio_in, audio_cached, audio_out = price["audio"]
    return (
        (input_text - cached_text) * text_in + cached_text * text_cached + output_text * text_out
        + (input_audio - cached_audio) * audio_in + cached_audio * audio_cached + output_audio * audio_out
    ) / 1_000_000
