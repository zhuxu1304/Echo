"""Developer-mode ('god view') endpoints. Disabled when DEV_MODE_ALLOWED=false."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel

from app.analysis.usage import UsageSummary, summarize
from app.api.routes import AppContainer, get_container
from app.case.persona import Level
from app.engine.state import build_state, first_disclosures

dev_router = APIRouter(prefix="/api/dev")


def require_dev(c: AppContainer = Depends(get_container)) -> AppContainer:
    if not c.dev_mode_allowed:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Developer mode is disabled on this server")
    return c


class OptionItem(BaseModel):
    id: str
    label: str


class DevOptions(BaseModel):
    cases: list[OptionItem]
    personas: list[OptionItem]


class PersonaTraits(BaseModel):
    id: str
    label: str
    summary: str
    style: list[str]
    initial_trust: tuple[int, int]
    initial_rapport: tuple[int, int]
    trust_threshold: int
    sensitive_groups: list[str]
    sensitive_threshold: int
    signal_weights: dict[str, tuple[int, int]]


class GodFact(BaseModel):
    id: str
    section: str
    topic_label: str
    level: Level
    weight: int
    statement: str
    status: Literal["said", "locked"]
    said_turn: int | None


class TimelinePoint(BaseModel):
    turn: int
    exchange_id: str
    student_text: str
    signals: list[str]
    deltas: dict[str, tuple[int, int]]
    trust: int
    rapport: int


class GodView(BaseModel):
    case_id: str
    case_title: str
    working_diagnosis: str
    summary: str
    evidence: list[str]
    persona: PersonaTraits
    initial_trust: int
    initial_rapport: int
    seed: int
    trust: int
    rapport: int
    timeline: list[TimelinePoint]
    facts: list[GodFact]


@dev_router.get("/options", response_model=DevOptions)
def options(c: AppContainer = Depends(require_dev)) -> DevOptions:
    first = next(iter(c.cases.values()))
    return DevOptions(
        cases=[
            OptionItem(id=k.id, label=f"{k.title} (added)" if k.id in c.uploaded_case_ids else k.title)
            for k in c.cases.values()
        ],
        personas=[OptionItem(id=p.id, label=p.label) for p in first.personas],
    )


@dev_router.get("/branches/{branch_id}/god", response_model=GodView)
def god_view(branch_id: str, c: AppContainer = Depends(require_dev)) -> GodView:
    branch = c.repo.get_branch(branch_id)
    session = c.repo.get_session(branch.session_id)
    case = c.case(session.case_id)
    persona = case.persona(session.persona_id)
    path = c.repo.get_path(branch.head_exchange_id)
    state = build_state(path, session.initial)
    turn_of = {ex.id: i + 1 for i, ex in enumerate(path)}
    said = {fid: turn_of[ex.id] for fid, ex in first_disclosures(path).items()}
    return GodView(
        case_id=case.id,
        case_title=case.title,
        working_diagnosis=case.working_diagnosis,
        summary=case.summary,
        evidence=list(case.evidence),
        persona=PersonaTraits(**persona.model_dump(include=set(PersonaTraits.model_fields))),
        initial_trust=session.initial_trust,
        initial_rapport=session.initial_rapport,
        seed=session.seed,
        trust=state.trust,
        rapport=state.rapport,
        timeline=[
            TimelinePoint(
                turn=turn_of[ex.id],
                exchange_id=ex.id,
                student_text=ex.student_text,
                signals=list(ex.relationship.signals),
                deltas=dict(ex.relationship.deltas),
                trust=ex.relationship.trust_after,
                rapport=ex.relationship.rapport_after,
            )
            for ex in path
            if ex.relationship is not None
        ],
        facts=[
            GodFact(
                id=f.id,
                section=case.group_of(f.topic).section,
                topic_label=case.topic_label(f.topic),
                level=persona.level_of(f),
                weight=f.weight,
                statement=f.statement,
                status="said" if f.id in said else "locked",
                said_turn=said.get(f.id),
            )
            for f in case.facts
        ],
    )


@dev_router.get("/usage", response_model=UsageSummary)
def usage(session_id: str | None = None, c: AppContainer = Depends(require_dev)) -> UsageSummary:
    """Token usage and estimated cost, for all sessions or one session."""
    if session_id is not None:
        c.repo.get_session(session_id)  # 404 for unknown session
    return summarize(c.repo.iter_exchanges(session_id))
