"""Interfaces of the three LLM-backed pipeline stages."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from app.case.models import Case, Fact, Persona
from app.engine.types import Classification, GenerationResult, HistoryTurn, Verification


class LLMError(Exception):
    """An LLM call failed or returned unusable output."""


@dataclass(frozen=True)
class GenerationContext:
    case: Case
    persona: Persona
    utterance: str
    history: tuple[HistoryTurn, ...]
    classification: Classification
    allowed_new: tuple[Fact, ...]
    already_said: tuple[Fact, ...]
    withheld: tuple[Fact, ...]
    reasons: dict[str, str]
    deferred: tuple[Fact, ...] = ()
    trust: int = 50
    rapport: int = 50
    signals: tuple[str, ...] = ()  # communication signals of this turn

    @property
    def permitted_ids(self) -> frozenset[str]:
        return frozenset(f.id for f in self.allowed_new + self.already_said)


class Classifier(Protocol):
    async def classify(
        self, case: Case, utterance: str, history: tuple[HistoryTurn, ...]
    ) -> Classification: ...


class Generator(Protocol):
    async def generate(self, ctx: GenerationContext, feedback: str | None) -> GenerationResult: ...


class Verifier(Protocol):
    async def verify(
        self, ctx: GenerationContext, reply: str, claimed: tuple[str, ...]
    ) -> Verification: ...
