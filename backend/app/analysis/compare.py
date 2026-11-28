"""Compare two branches: which question gained which fact."""

from __future__ import annotations

from collections.abc import Sequence

from pydantic import BaseModel, ConfigDict

from app.analysis.coverage import FactEvidence, evidence_map, missing_subtopics, ordered
from app.case.models import Case
from app.engine.types import ExchangeRecord


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True)


class TurnRef(_Frozen):
    exchange_id: str
    turn_number: int
    student_text: str
    patient_text: str


class FollowUp(_Frozen):
    """A cue worth pursuing: something in this area was confirmed, details were not."""

    group_label: str
    confirmed: tuple[str, ...]
    unexplored: tuple[str, ...]
    anchor: TurnRef


class BranchSide(_Frozen):
    branch_id: str
    name: str
    confirmed_count: int
    first_after_fork: TurnRef | None
    only_here: tuple[FactEvidence, ...]
    followups: tuple[FollowUp, ...]


class Comparison(_Frozen):
    fork_turn: int
    in_both: tuple[FactEvidence, ...]
    a: BranchSide
    b: BranchSide


def _shared_prefix(a: Sequence[ExchangeRecord], b: Sequence[ExchangeRecord]) -> int:
    n = 0
    for x, y in zip(a, b):
        if x.id != y.id:
            break
        n += 1
    return n


def _turn_ref(path: Sequence[ExchangeRecord], index: int) -> TurnRef | None:
    if index >= len(path):
        return None
    ex = path[index]
    return TurnRef(
        exchange_id=ex.id,
        turn_number=index + 1,
        student_text=ex.student_text,
        patient_text=ex.patient_text,
    )


def _followups(
    case: Case, path: Sequence[ExchangeRecord], evidence: dict[str, FactEvidence]
) -> tuple[FollowUp, ...]:
    cues: list[FollowUp] = []
    for group in case.topics:
        confirmed = ordered(case, evidence, {f.id for f in case.facts_in_group(group.id)})
        missing = missing_subtopics(case, group, path)
        if not confirmed or not missing:
            continue
        latest = max(confirmed, key=lambda e: e.turn_number)
        cues.append(
            FollowUp(
                group_label=group.label,
                confirmed=tuple(e.statement for e in confirmed),
                unexplored=tuple(m.label for m in missing),
                anchor=TurnRef(
                    exchange_id=latest.exchange_id,
                    turn_number=latest.turn_number,
                    student_text=latest.student_text,
                    patient_text=latest.patient_text,
                ),
            )
        )
    return tuple(cues)


def _side(
    case: Case,
    branch_id: str,
    name: str,
    path: Sequence[ExchangeRecord],
    evidence: dict[str, FactEvidence],
    only_ids: set[str],
    prefix: int,
) -> BranchSide:
    return BranchSide(
        branch_id=branch_id,
        name=name,
        confirmed_count=len(evidence),
        first_after_fork=_turn_ref(path, prefix),
        only_here=tuple(ordered(case, evidence, only_ids)),
        followups=_followups(case, path, evidence),
    )


def compare_branches(
    case: Case,
    a: tuple[str, str, Sequence[ExchangeRecord]],
    b: tuple[str, str, Sequence[ExchangeRecord]],
) -> Comparison:
    """`a` and `b` are (branch_id, branch_name, path)."""
    (a_id, a_name, a_path), (b_id, b_name, b_path) = a, b
    prefix = _shared_prefix(a_path, b_path)
    ev_a, ev_b = evidence_map(case, a_path), evidence_map(case, b_path)
    both = set(ev_a) & set(ev_b)
    return Comparison(
        fork_turn=prefix,
        in_both=tuple(ordered(case, ev_b, both)),
        a=_side(case, a_id, a_name, a_path, ev_a, set(ev_a) - both, prefix),
        b=_side(case, b_id, b_name, b_path, ev_b, set(ev_b) - both, prefix),
    )
