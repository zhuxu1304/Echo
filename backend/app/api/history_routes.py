"""Chat history: past consultations to continue (open) or fork again (ended)."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel

from app.api.routes import AppContainer, get_container
from app.storage.chat_history import SessionSummary, summarize

history_router = APIRouter(prefix="/api")


class SessionSummaryView(BaseModel):
    """Case identity is included for developer mode and finished reviews; the UI hides it otherwise."""

    id: str
    case_id: str
    case_title: str
    patient_name: str
    patient_age: int
    created_at: str
    last_activity: str
    status: Literal["open", "ended"]
    turns: int
    branch_count: int
    resume_branch_id: str | None
    review_branch_id: str
    retry_exchange_id: str | None
    last_student_text: str | None
    diagnosis: str | None


def _view(c: AppContainer, summary: SessionSummary) -> SessionSummaryView | None:
    s = summary.session
    case = c.cases.get(s.case_id)
    if case is None:  # the case file was removed since; the chat cannot be replayed
        return None
    return SessionSummaryView(
        id=s.id,
        case_id=s.case_id,
        case_title=case.title,
        patient_name=case.patient.name,
        patient_age=case.patient.age,
        created_at=s.created_at,
        last_activity=summary.last_activity,
        status=summary.status,
        turns=summary.turns,
        branch_count=summary.branch_count,
        resume_branch_id=summary.resume_branch_id,
        review_branch_id=summary.review_branch_id,
        retry_exchange_id=summary.retry_exchange_id,
        last_student_text=summary.last_student_text,
        diagnosis=summary.diagnosis,
    )


@history_router.get("/sessions", response_model=list[SessionSummaryView])
def list_sessions(
    limit: int = Query(default=20, ge=1, le=100), c: AppContainer = Depends(get_container)
) -> list[SessionSummaryView]:
    """Consultations with at least one turn, most recently active first."""
    views = (_view(c, summarize(session, heads)) for session, heads in c.repo.recent_sessions(limit))
    return [v for v in views if v is not None]


@history_router.delete("/sessions/{session_id}", status_code=204)
def delete_session(session_id: str, c: AppContainer = Depends(get_container)) -> None:
    """Delete a consultation and all its attempts. Safe to retry."""
    c.repo.delete_session(session_id)
