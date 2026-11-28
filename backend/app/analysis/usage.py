"""Aggregate LLM token usage and estimated cost over stored exchanges."""

from __future__ import annotations

from collections.abc import Iterable

from pydantic import BaseModel, ConfigDict

from app.engine.types import CallUsage, ExchangeRecord


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True)


class ModelUsage(_Frozen):
    model: str
    calls: int
    input_tokens: int
    cached_tokens: int
    output_tokens: int
    cost_usd: float | None  # None if any call of this model had no known price


class UsageSummary(_Frozen):
    turns: int
    calls: int
    input_tokens: int
    cached_tokens: int
    output_tokens: int
    cost_usd: float
    cost_complete: bool  # False if some calls used a model without a known price
    by_model: tuple[ModelUsage, ...]


def _model_usage(model: str, calls: list[CallUsage]) -> ModelUsage:
    costs = [c.cost_usd for c in calls]
    return ModelUsage(
        model=model,
        calls=len(calls),
        input_tokens=sum(c.input_tokens for c in calls),
        cached_tokens=sum(c.cached_tokens for c in calls),
        output_tokens=sum(c.output_tokens for c in calls),
        cost_usd=None if any(c is None for c in costs) else sum(c for c in costs if c is not None),
    )


def summarize(exchanges: Iterable[ExchangeRecord]) -> UsageSummary:
    turns = 0
    by_model: dict[str, list[CallUsage]] = {}
    for ex in exchanges:
        turns += 1
        for call in ex.usage:
            by_model.setdefault(call.model, []).append(call)
    models = tuple(_model_usage(m, calls) for m, calls in sorted(by_model.items()))
    return UsageSummary(
        turns=turns,
        calls=sum(m.calls for m in models),
        input_tokens=sum(m.input_tokens for m in models),
        cached_tokens=sum(m.cached_tokens for m in models),
        output_tokens=sum(m.output_tokens for m in models),
        cost_usd=round(sum(m.cost_usd or 0.0 for m in models), 4),
        cost_complete=all(m.cost_usd is not None for m in models),
        by_model=models,
    )
