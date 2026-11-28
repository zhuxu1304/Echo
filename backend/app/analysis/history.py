"""Structured patient history built only from confirmed facts (no LLM)."""

from __future__ import annotations

from collections.abc import Sequence

from pydantic import BaseModel, ConfigDict

from app.analysis.coverage import FactEvidence, MissingTopic, evidence_map, missing_subtopics, ordered
from app.case.models import Case
from app.engine.types import ExchangeRecord


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True)


class GroupSummary(_Frozen):
    group_id: str
    label: str
    confirmed: tuple[FactEvidence, ...]
    missing: tuple[MissingTopic, ...]


class HistorySection(_Frozen):
    name: str
    groups: tuple[GroupSummary, ...]


class RevealedFact(_Frozen):
    fact_id: str
    topic_label: str
    statement: str


class StructuredHistory(_Frozen):
    sections: tuple[HistorySection, ...]
    confirmed_count: int
    total_count: int
    revealed: tuple[RevealedFact, ...] | None = None


def structured_history(
    case: Case, path: Sequence[ExchangeRecord], reveal: bool = False
) -> StructuredHistory:
    evidence = evidence_map(case, path)
    sections = tuple(
        HistorySection(
            name=name,
            groups=tuple(
                GroupSummary(
                    group_id=g.id,
                    label=g.label,
                    confirmed=tuple(
                        ordered(case, evidence, {f.id for f in case.facts_in_group(g.id)})
                    ),
                    missing=tuple(missing_subtopics(case, g, path)),
                )
                for g in case.topics
                if g.section == name
            ),
        )
        for name in case.sections
    )
    revealed = (
        tuple(
            RevealedFact(
                fact_id=f.id, topic_label=case.topic_label(f.topic), statement=f.statement
            )
            for f in case.facts
            if f.id not in evidence
        )
        if reveal
        else None
    )
    return StructuredHistory(
        sections=sections,
        confirmed_count=len(evidence),
        total_count=len(case.facts),
        revealed=revealed,
    )
