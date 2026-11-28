"""Answer key for the student's final diagnosis (part of a case file)."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class DiagnosisRule(_Frozen):
    """Matches when every term in `all` and no term in `none` appears.

    Terms match at word starts, case-insensitive: 'angin' matches 'angina',
    'type 2 diabet' matches 'Type 2 diabetes mellitus'.
    """

    all: tuple[str, ...] = Field(min_length=1)
    none: tuple[str, ...] = ()
    label: str  # what the student named, e.g. "Unstable angina"
    feedback: str = ""  # why this answer is (not quite) right for this case
    score: int | None = Field(default=None, ge=0, le=100)  # overrides the category default


class DiagnosisKey(_Frozen):
    accepted: tuple[DiagnosisRule, ...] = Field(min_length=1)  # the working diagnosis and synonyms
    partial: tuple[DiagnosisRule, ...] = ()  # right direction, imprecise or wrong subtype
    differentials: tuple[DiagnosisRule, ...] = ()  # plausible but wrong for this patient
