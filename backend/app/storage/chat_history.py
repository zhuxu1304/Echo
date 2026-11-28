"""Chat history summaries: what a past consultation looks like and how to pick it up again.

A consultation (session) can be continued while one of its branches is still
open. Once every branch has ended (finished with a diagnosis, or the patient
walked out) the student can only fork a new attempt; `retry_exchange_id` is the
turn that fork starts from.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from app.engine.types import ExchangeRecord
from app.storage.repository import BranchRecord, SessionRecord

HistoryStatus = Literal["open", "ended"]
BranchHead = tuple[BranchRecord, ExchangeRecord | None]


@dataclass(frozen=True)
class SessionSummary:
    session: SessionRecord
    status: HistoryStatus
    last_activity: str
    turns: int
    branch_count: int
    resume_branch_id: str | None
    review_branch_id: str
    retry_exchange_id: str | None
    last_student_text: str | None
    diagnosis: str | None


def _activity(head: BranchHead) -> str:
    branch, exchange = head
    return max(branch.created_at, exchange.created_at) if exchange is not None else branch.created_at


def _is_open(head: BranchHead) -> bool:
    branch, exchange = head
    return not branch.finished and not (exchange and exchange.walked_out and exchange.playback == "full")


def _retry_point(head: BranchHead) -> str | None:
    """The last turn a new attempt may fork from: never the turn the patient left on."""
    _, exchange = head
    if exchange is None:
        return None
    if exchange.walked_out:
        return exchange.parent_id
    return exchange.id if exchange.playback == "full" else exchange.parent_id


def summarize(session: SessionRecord, heads: tuple[BranchHead, ...]) -> SessionSummary:
    if not heads:
        raise ValueError(f"Session '{session.id}' has no branches")
    latest = max(heads, key=_activity)
    open_heads = [h for h in heads if _is_open(h)]
    resume = max(open_heads, key=_activity) if open_heads else None
    _, latest_exchange = latest
    return SessionSummary(
        session=session,
        status="open" if resume else "ended",
        last_activity=_activity(latest),
        turns=max((ex.depth + 1 for _, ex in heads if ex is not None), default=0),
        branch_count=len(heads),
        resume_branch_id=resume[0].id if resume else None,
        review_branch_id=latest[0].id,
        retry_exchange_id=None if resume else _retry_point(latest),
        last_student_text=latest_exchange.student_text if latest_exchange else None,
        diagnosis=latest[0].diagnosis,
    )
