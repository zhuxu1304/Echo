"""Value objects passed between pipeline stages and stored per exchange."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Playback = Literal["full", "partial"]


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True)


class Classification(_Frozen):
    """What the student asked (layer 1) and how they communicated."""

    topics: tuple[str, ...] = ()
    empathy: bool = False
    needs_clarification: bool = False
    note: str = ""
    signals: tuple[str, ...] = ()  # communication signals, see app.case.persona.SIGNALS


class RelationshipUpdate(_Frozen):
    """Trust/rapport change caused by one student utterance."""

    signals: tuple[str, ...] = ()
    deltas: dict[str, tuple[int, int]] = Field(default_factory=dict)
    trust_before: int = 50
    trust_after: int = 50
    rapport_before: int = 50
    rapport_after: int = 50


class Disclosure(_Frozen):
    """What the program allows the patient to say this turn (layer 2)."""

    allowed_new: tuple[str, ...] = ()
    withheld: tuple[str, ...] = ()  # L3 asked specifically, but no empathy yet
    deferred: tuple[str, ...] = ()  # group asked broadly; details need a specific question
    reasons: dict[str, str] = Field(default_factory=dict)


class GenerationResult(_Frozen):
    reply: str
    used_fact_ids: tuple[str, ...] = ()


class Verification(_Frozen):
    checked: bool = True
    # Facts the generator claimed to use but the reply does not actually convey.
    disputed_fact_ids: tuple[str, ...] = ()
    leaked_fact_ids: tuple[str, ...] = ()
    contradictions: tuple[str, ...] = ()
    fabrications: tuple[str, ...] = ()
    error: str = ""

    @property
    def ok(self) -> bool:
        return not (self.leaked_fact_ids or self.contradictions or self.fabrications)


class Attempt(_Frozen):
    reply: str
    used_fact_ids: tuple[str, ...]
    illegal_fact_ids: tuple[str, ...]
    verification: Verification
    accepted: bool


class TurnOutcome(_Frozen):
    """Everything the pipeline produced for one student utterance."""

    patient_text: str
    classification: Classification
    disclosure: Disclosure
    said_fact_ids: tuple[str, ...]
    attempts: tuple[Attempt, ...]
    fallback_used: bool
    timings_ms: dict[str, int]
    relationship: RelationshipUpdate | None = None


class ExchangeRecord(_Frozen):
    """One persisted student question + patient answer (a node in the turn tree)."""

    id: str
    session_id: str
    branch_id: str
    parent_id: str | None
    depth: int
    student_text: str
    patient_text: str
    classification: Classification
    disclosure: Disclosure
    said_fact_ids: tuple[str, ...]
    attempts: tuple[Attempt, ...]
    fallback_used: bool
    playback: Playback
    timings_ms: dict[str, int]
    created_at: str
    relationship: RelationshipUpdate | None = None


class HistoryTurn(_Frozen):
    student: str
    patient: str
