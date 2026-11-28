"""Semantic fallback for grading a diagnosis the answer key does not recognise.

An LLM (or, offline, a word-overlap estimate) rates how clinically close the
student's answer is to the working diagnosis, as a relative score 0-100. It
runs once when the attempt is finished and the result is stored, so the grade
never changes on re-reading.
"""

from __future__ import annotations

import re
from typing import Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field

from app.case.models import Case

SemanticVerdict = Literal["correct", "partial", "differential", "wrong"]

# Relative score -> verdict, shared by every judge so the bands stay consistent.
_BANDS: tuple[tuple[int, SemanticVerdict], ...] = ((85, "correct"), (40, "partial"), (10, "differential"))

_NEGATION = re.compile(r"\b(not|isn ?t|rule[sd]? out|excluded?|unlikely|doubt(ful)?)\b", re.IGNORECASE)


class SemanticJudgement(BaseModel):
    model_config = ConfigDict(frozen=True)

    score: int = Field(ge=0, le=100)  # clinical closeness to the working diagnosis
    matched: str = Field(default="", max_length=120)  # what the student named, in clinical terms
    feedback: str = Field(max_length=600)
    judge: str  # model name, or "offline-overlap"

    @property
    def verdict(self) -> SemanticVerdict:
        return next((v for threshold, v in _BANDS if self.score >= threshold), "wrong")


class DiagnosisJudge(Protocol):
    async def judge(self, case: Case, diagnosis: str) -> SemanticJudgement: ...


def is_negated(text: str) -> bool:
    """'not angina', 'rule out MI': keywords alone would read these the wrong way round."""
    return _NEGATION.search(text) is not None
