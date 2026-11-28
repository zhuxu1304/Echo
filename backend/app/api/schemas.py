"""Request validation and response shapes for the HTTP API."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.case.models import Case, Level
from app.engine.emotion import Emotion, patient_emotion
from app.engine.types import Attempt, ExchangeRecord
from app.storage.repository import BranchRecord, SessionRecord

MAX_UTTERANCE = 1000


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


# ---- requests -------------------------------------------------------------


class CreateSessionRequest(_Strict):
    """Empty body = fully random session. Overrides need developer mode."""

    case_id: str | None = Field(default=None, min_length=1, max_length=100)
    persona_id: str | None = Field(default=None, min_length=1, max_length=100)
    initial_trust: int | None = Field(default=None, ge=0, le=100)
    initial_rapport: int | None = Field(default=None, ge=0, le=100)
    seed: int | None = Field(default=None, ge=0, le=2**31 - 1)

    def has_overrides(self) -> bool:
        return any(
            v is not None
            for v in (self.case_id, self.persona_id, self.initial_trust, self.initial_rapport, self.seed)
        )


class MessageRequest(_Strict):
    text: str = Field(min_length=1, max_length=MAX_UTTERANCE)
    await_playback: bool = False
    warmup_id: str | None = Field(default=None, max_length=64)

    @field_validator("text")
    @classmethod
    def _not_blank(cls, v: str) -> str:
        stripped = v.strip()
        if not stripped:
            raise ValueError("text must not be blank")
        return stripped


class FinishRequest(_Strict):
    diagnosis: str | None = Field(default=None, max_length=200)

    @field_validator("diagnosis")
    @classmethod
    def _blank_is_none(cls, v: str | None) -> str | None:
        return v.strip() or None if v is not None else None


class ForkRequest(_Strict):
    exchange_id: str = Field(min_length=1, max_length=64)
    name: str | None = Field(default=None, max_length=60)


# ---- responses ------------------------------------------------------------


class PersonaView(BaseModel):
    id: str
    label: str
    summary: str


class CaseView(BaseModel):
    id: str
    title: str
    patient_name: str
    patient_age: int
    setting: str


class FactView(BaseModel):
    id: str
    topic: str
    topic_label: str
    level: Level
    statement: str
    reason: str = ""


class AttemptView(BaseModel):
    reply: str
    used_fact_ids: list[str]
    illegal_fact_ids: list[str]
    accepted: bool
    verified: bool
    verifier_error: str
    disputed_fact_ids: list[str]
    dispute_reasons: dict[str, str]
    leaked_fact_ids: list[str]
    contradictions: list[str]
    fabrications: list[str]


class RelationshipView(BaseModel):
    signals: list[str]
    deltas: dict[str, tuple[int, int]]
    trust_before: int
    trust_after: int
    rapport_before: int
    rapport_after: int


class UsageView(BaseModel):
    stage: str
    model: str
    input_tokens: int
    cached_tokens: int
    output_tokens: int
    cost_usd: float | None


class ExchangeDebug(BaseModel):
    relationship: RelationshipView | None
    usage: list[UsageView]
    topics: list[str]
    topic_labels: list[str]
    empathy: bool
    needs_clarification: bool
    classifier_note: str
    allowed_new: list[FactView]
    withheld: list[FactView]
    deferred: list[FactView]
    said: list[FactView]
    attempts: list[AttemptView]
    fallback_used: bool
    timings_ms: dict[str, int]


class ExchangeView(BaseModel):
    id: str
    parent_id: str | None
    turn_number: int
    branch_id: str
    student_text: str
    patient_text: str
    playback: str
    walked_out: bool
    # How the patient feels after this turn (drives avatar face and voice tone).
    emotion: Emotion
    debug: ExchangeDebug


class BranchView(BaseModel):
    id: str
    name: str
    forked_from_exchange_id: str | None
    head_exchange_id: str | None
    finished: bool = False
    diagnosis: str | None = None


class BranchDetail(BranchView):
    exchanges: list[ExchangeView]


class SessionView(BaseModel):
    """Persona / case identity is included for developer mode; the student UI hides it."""

    id: str
    case_id: str
    case_title: str
    patient_name: str
    patient_age: int
    patient_sex: str
    patient_avatar: str | None
    setting: str
    persona_id: str
    persona_label: str
    initial_trust: int
    initial_rapport: int
    branches: list[BranchView]


# ---- builders -------------------------------------------------------------


def case_view(case: Case) -> CaseView:
    return CaseView(
        id=case.id,
        title=case.title,
        patient_name=case.patient.name,
        patient_age=case.patient.age,
        setting=case.patient.setting,
    )


def branch_view(b: BranchRecord) -> BranchView:
    return BranchView(
        id=b.id,
        name=b.name,
        forked_from_exchange_id=b.forked_from_exchange_id,
        head_exchange_id=b.head_exchange_id,
        finished=b.finished,
        diagnosis=b.diagnosis,
    )


def session_view(case: Case, s: SessionRecord, branches: tuple[BranchRecord, ...]) -> SessionView:
    return SessionView(
        id=s.id,
        case_id=s.case_id,
        case_title=case.title,
        patient_name=case.patient.name,
        patient_age=case.patient.age,
        patient_sex=case.patient.sex,
        patient_avatar=case.patient.avatar,
        setting=case.patient.setting,
        persona_id=s.persona_id,
        persona_label=case.persona(s.persona_id).label,
        initial_trust=s.initial_trust,
        initial_rapport=s.initial_rapport,
        branches=[branch_view(b) for b in branches],
    )


def _fact_views(case: Case, persona_id: str, ids: tuple[str, ...], reasons: dict[str, str]) -> list[FactView]:
    persona = case.persona(persona_id)
    views = []
    for fid in ids:
        if not case.has_fact(fid):
            continue
        f = case.fact(fid)
        views.append(
            FactView(
                id=f.id,
                topic=f.topic,
                topic_label=case.topic_label(f.topic),
                level=persona.level_of(f),
                statement=f.statement,
                reason=reasons.get(fid, ""),
            )
        )
    return views


def _attempt_view(a: Attempt) -> AttemptView:
    v = a.verification
    return AttemptView(
        reply=a.reply,
        used_fact_ids=list(a.used_fact_ids),
        illegal_fact_ids=list(a.illegal_fact_ids),
        accepted=a.accepted,
        verified=v.checked,
        verifier_error=v.error,
        disputed_fact_ids=list(v.disputed_fact_ids),
        dispute_reasons=dict(v.dispute_reasons),
        leaked_fact_ids=list(v.leaked_fact_ids),
        contradictions=list(v.contradictions),
        fabrications=list(v.fabrications),
    )


def exchange_view(case: Case, persona_id: str, ex: ExchangeRecord, turn_number: int) -> ExchangeView:
    c, d = ex.classification, ex.disclosure
    return ExchangeView(
        id=ex.id,
        parent_id=ex.parent_id,
        turn_number=turn_number,
        branch_id=ex.branch_id,
        student_text=ex.student_text,
        patient_text=ex.patient_text,
        playback=ex.playback,
        walked_out=ex.walked_out,
        emotion=exchange_emotion(persona_id, ex),
        debug=ExchangeDebug(
            relationship=RelationshipView(**ex.relationship.model_dump()) if ex.relationship else None,
            usage=[UsageView(**u.model_dump()) for u in ex.usage],
            topics=list(c.topics),
            topic_labels=[case.topic_label(t) for t in c.topics],
            empathy=c.empathy,
            needs_clarification=c.needs_clarification,
            classifier_note=c.note,
            allowed_new=_fact_views(case, persona_id, d.allowed_new, d.reasons),
            withheld=_fact_views(case, persona_id, d.withheld, {}),
            deferred=_fact_views(case, persona_id, d.deferred, {}),
            said=_fact_views(case, persona_id, ex.said_fact_ids, {}),
            attempts=[_attempt_view(a) for a in ex.attempts],
            fallback_used=ex.fallback_used,
            timings_ms=dict(ex.timings_ms),
        ),
    )


def exchange_emotion(persona_id: str, ex: ExchangeRecord) -> Emotion:
    rel = ex.relationship
    if rel is None:
        return Emotion(mood="neutral")
    return patient_emotion(persona_id, rel.trust_after, rel.rapport_after, rel, ex.walked_out)
