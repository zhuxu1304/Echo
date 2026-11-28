"""Branch state derived purely from the path root -> current exchange.

Because state is recomputed from the path, a fork can never see facts (or
trust changes) that another branch produced later: isolation by construction.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field

from app.engine.types import ExchangeRecord, HistoryTurn

DEFAULT_INITIAL = (50, 50)


@dataclass(frozen=True)
class BranchState:
    disclosed: frozenset[str]
    asked_topics: frozenset[str]
    trust: int = 50
    rapport: int = 50
    signal_counts: dict[str, int] = field(default_factory=dict)
    turns: int = 0  # exchanges already on this path

    @property
    def empathy_shown(self) -> bool:
        return self.signal_counts.get("empathy", 0) > 0


EMPTY_STATE = BranchState(disclosed=frozenset(), asked_topics=frozenset())


def build_state(
    path: Sequence[ExchangeRecord], initial: tuple[int, int] = DEFAULT_INITIAL
) -> BranchState:
    disclosed: set[str] = set()
    asked: set[str] = set()
    counts: Counter[str] = Counter()
    trust, rapport = initial
    for ex in path:
        asked.update(ex.classification.topics)
        if ex.relationship is not None:
            counts.update(ex.relationship.signals)
            trust, rapport = ex.relationship.trust_after, ex.relationship.rapport_after
        elif ex.classification.empathy:
            counts.update(["empathy"])
        # Only fully played answers count as heard by the student.
        if ex.playback == "full":
            disclosed.update(ex.said_fact_ids)
    return BranchState(
        disclosed=frozenset(disclosed),
        asked_topics=frozenset(asked),
        trust=trust,
        rapport=rapport,
        signal_counts=dict(counts),
        turns=len(path),
    )


def recent_history(path: Sequence[ExchangeRecord], limit: int) -> tuple[HistoryTurn, ...]:
    tail = path[-limit:] if limit > 0 else ()
    return tuple(HistoryTurn(student=ex.student_text, patient=ex.patient_text) for ex in tail)


def first_disclosures(path: Sequence[ExchangeRecord]) -> dict[str, ExchangeRecord]:
    """Map fact id -> exchange in which the fact was first disclosed on this path."""
    found: dict[str, ExchangeRecord] = {}
    for ex in path:
        if ex.playback != "full":
            continue
        for fid in ex.said_fact_ids:
            found.setdefault(fid, ex)
    return found
