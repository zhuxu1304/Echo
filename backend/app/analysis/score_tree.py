"""Per-turn score history for every branch of a session (the 'score tree').

Each branch's score at turn k is the score of its path root -> k, so the turns a
fork shares with its parent have identical, fixed scores. Prefix scores are
cached by exchange id and computed once. The original branch is the official
first attempt; forks are practice attempts compared at the same turn count.
"""

from __future__ import annotations

from collections.abc import Sequence

from pydantic import BaseModel, ConfigDict, computed_field

from app.analysis.scoring import score_branch
from app.case.models import Case
from app.engine.types import ExchangeRecord


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True)


class TurnScore(_Frozen):
    exchange_id: str
    turn: int
    student_text: str
    total: int
    history_points: int
    communication_points: int
    delta: int  # change of the total caused by this turn
    trust: int
    rapport: int
    signals: tuple[str, ...]
    gained: tuple[str, ...]  # topic labels of facts first confirmed in this turn


class BranchTimeline(_Frozen):
    branch_id: str
    name: str
    is_original: bool
    fork_turn: int  # number of turns shared with the branch it was forked from (0 = original)
    points: tuple[TurnScore, ...]

    @computed_field  # type: ignore[prop-decorator]
    @property
    def final_total(self) -> int:
        return self.points[-1].total if self.points else 0


class ScoreTree(_Frozen):
    original_branch_id: str
    initial_total: int  # score before any turn (communication base)
    branches: tuple[BranchTimeline, ...]


class _PrefixScorer:
    """Scores path prefixes, caching by the exchange id that ends the prefix."""

    def __init__(self, case: Case, initial: tuple[int, int]) -> None:
        self._case = case
        self._initial = initial
        self._cache: dict[str, TurnScore] = {}

    def initial_total(self) -> int:
        return score_branch(self._case, (), self._initial).total

    def timeline(self, path: Sequence[ExchangeRecord]) -> tuple[TurnScore, ...]:
        points: list[TurnScore] = []
        previous_total = self.initial_total()
        for k, ex in enumerate(path, start=1):
            if ex.id not in self._cache:
                self._cache[ex.id] = self._score(path[:k], ex, k, previous_total)
            point = self._cache[ex.id]
            points.append(point)
            previous_total = point.total
        return tuple(points)

    def _score(
        self, prefix: Sequence[ExchangeRecord], ex: ExchangeRecord, turn: int, previous_total: int
    ) -> TurnScore:
        card = score_branch(self._case, prefix, self._initial)
        rel = ex.relationship
        gained = tuple(
            dict.fromkeys(
                self._case.topic_label(self._case.fact(fid).topic)
                for fid in ex.said_fact_ids
                if self._case.has_fact(fid)
            )
        )
        return TurnScore(
            exchange_id=ex.id,
            turn=turn,
            student_text=ex.student_text,
            total=card.total,
            history_points=card.history_points,
            communication_points=card.communication_points,
            delta=card.total - previous_total,
            trust=card.final_trust,
            rapport=card.final_rapport,
            signals=rel.signals if rel else (),
            gained=gained,
        )


def build_score_tree(
    case: Case,
    initial: tuple[int, int],
    branches: Sequence[tuple[str, str, str | None, Sequence[ExchangeRecord]]],
) -> ScoreTree:
    """`branches` = (branch_id, name, forked_from_exchange_id, path), original first."""
    if not branches:
        raise ValueError("A session has at least one branch")
    scorer = _PrefixScorer(case, initial)
    timelines: list[BranchTimeline] = []
    for index, (branch_id, name, forked_from, path) in enumerate(branches):
        fork_turn = next((k for k, ex in enumerate(path, 1) if ex.id == forked_from), 0)
        timelines.append(
            BranchTimeline(
                branch_id=branch_id,
                name=name,
                is_original=index == 0,
                fork_turn=fork_turn,
                points=scorer.timeline(path),
            )
        )
    return ScoreTree(
        original_branch_id=branches[0][0],
        initial_total=scorer.initial_total(),
        branches=tuple(timelines),
    )
