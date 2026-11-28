"""Shared helpers: which facts/subtopics a path has covered."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Literal

from pydantic import BaseModel, ConfigDict

from app.case.models import Case, TopicGroup
from app.engine.state import build_state, first_disclosures
from app.engine.types import ExchangeRecord

MissingStatus = Literal["not_asked", "asked_broadly", "asked_not_disclosed"]


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True)


class FactEvidence(_Frozen):
    """A confirmed fact, located at the exchange where it was first said."""

    fact_id: str
    topic_label: str
    statement: str
    exchange_id: str
    turn_number: int
    student_text: str
    patient_text: str


class MissingTopic(_Frozen):
    topic_id: str
    label: str
    status: MissingStatus
    description: str = ""  # what this part of the history is about (a hint what to ask)


def evidence_map(case: Case, path: Sequence[ExchangeRecord]) -> dict[str, FactEvidence]:
    turn_of = {ex.id: i + 1 for i, ex in enumerate(path)}
    found = first_disclosures(path)
    return {
        fid: FactEvidence(
            fact_id=fid,
            topic_label=case.topic_label(case.fact(fid).topic),
            statement=case.fact(fid).statement,
            exchange_id=ex.id,
            turn_number=turn_of[ex.id],
            student_text=ex.student_text,
            patient_text=ex.patient_text,
        )
        for fid, ex in found.items()
        if case.has_fact(fid)
    }


def ordered(case: Case, evidence: dict[str, FactEvidence], ids: set[str]) -> list[FactEvidence]:
    return [evidence[f.id] for f in case.facts if f.id in ids and f.id in evidence]


def missing_subtopics(
    case: Case, group: TopicGroup, path: Sequence[ExchangeRecord]
) -> list[MissingTopic]:
    state = build_state(path)
    missing: list[MissingTopic] = []
    for sub in group.subtopics:
        facts = case.facts_on_topic(sub.id)
        if not facts or all(f.id in state.disclosed for f in facts):
            continue
        if sub.id in state.asked_topics:
            status: MissingStatus = "asked_not_disclosed"
        elif group.id in state.asked_topics:
            status = "asked_broadly"
        else:
            status = "not_asked"
        missing.append(MissingTopic(topic_id=sub.id, label=sub.label, status=status, description=sub.description))
    return missing
