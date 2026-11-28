"""Score card for one branch: weighted history coverage + communication.

history        (max 60): 60 * confirmed fact weight / total fact weight
communication  (max 40): BASE + points per signal (positive ones capped)
Every communication item points at the turn that earned it.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence

from pydantic import BaseModel, ConfigDict

from app.analysis.coaching import tip_for
from app.case.models import Case
from app.engine.state import first_disclosures
from app.engine.types import ExchangeRecord

HISTORY_MAX = 60
COMMUNICATION_MAX = 40
COMMUNICATION_BASE = 11

# signal -> (points, max occurrences that score; None = every occurrence)
COMMUNICATION_POINTS: dict[str, tuple[int, int | None]] = {
    "introduction": (4, 1),
    "empathy": (3, 3),
    "open_question": (1, 6),
    "summary": (3, 2),
    "explanation": (2, 2),
    "jargon": (-2, None),
    "judgemental": (-5, None),
    "leading": (-2, None),
    "stacked": (-1, None),
    "dismissive": (-5, None),
    "inappropriate": (-10, None),
    "unprofessional": (-6, None),
    "repeat": (-1, None),
}

SIGNAL_LABELS: dict[str, str] = {
    "introduction": "Introduced yourself",
    "empathy": "Showed empathy",
    "open_question": "Asked an open question",
    "summary": "Summarised / checked understanding",
    "explanation": "Explained why you asked",
    "jargon": "Used medical jargon",
    "judgemental": "Sounded judgemental",
    "leading": "Asked a leading question",
    "stacked": "Stacked several questions at once",
    "dismissive": "Dismissed the patient's concern",
    "inappropriate": "Inappropriate or offensive remark",
    "unprofessional": "Crossed a professional boundary",
    "repeat": "Asked again about something already answered",
}


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True)


class ScoreItem(_Frozen):
    signal: str
    label: str
    points: int
    exchange_id: str
    turn_number: int
    student_text: str
    tip: str = ""  # what to do instead (only for behaviours that cost points)


class MissedKeyArea(_Frozen):
    topic_label: str
    weight: int


class ScoreCard(_Frozen):
    total: int
    grade: str
    history_points: int
    history_max: int
    communication_points: int
    communication_max: int
    confirmed_weight: int
    total_weight: int
    items: tuple[ScoreItem, ...]
    missed_key_areas: tuple[MissedKeyArea, ...]
    turns: int
    final_trust: int
    final_rapport: int


def _grade(total: int) -> str:
    if total >= 85:
        return "Excellent"
    if total >= 70:
        return "Good"
    if total >= 50:
        return "Satisfactory"
    return "Needs practice"


def _communication_items(path: Sequence[ExchangeRecord]) -> list[ScoreItem]:
    used: Counter[str] = Counter()
    items: list[ScoreItem] = []
    for turn, ex in enumerate(path, start=1):
        signals = ex.relationship.signals if ex.relationship else ex.classification.signals
        for signal in signals:
            if signal not in COMMUNICATION_POINTS:
                continue
            points, cap = COMMUNICATION_POINTS[signal]
            if cap is not None and used[signal] >= cap:
                continue
            used[signal] += 1
            items.append(
                ScoreItem(
                    signal=signal,
                    label=SIGNAL_LABELS[signal],
                    points=points,
                    exchange_id=ex.id,
                    turn_number=turn,
                    student_text=ex.student_text,
                    tip=tip_for(signal),
                )
            )
    return items


def score_branch(
    case: Case, path: Sequence[ExchangeRecord], initial: tuple[int, int]
) -> ScoreCard:
    confirmed = set(first_disclosures(path))
    total_weight = sum(f.weight for f in case.facts)
    confirmed_weight = sum(f.weight for f in case.facts if f.id in confirmed)
    history = round(HISTORY_MAX * confirmed_weight / total_weight) if total_weight else 0

    items = _communication_items(path)
    communication = max(
        0, min(COMMUNICATION_MAX, COMMUNICATION_BASE + sum(i.points for i in items))
    )
    missed_labels = dict.fromkeys(
        case.topic_label(f.topic) for f in case.facts if f.weight == 3 and f.id not in confirmed
    )
    last = next((ex.relationship for ex in reversed(path) if ex.relationship), None)
    trust, rapport = (last.trust_after, last.rapport_after) if last else initial
    total = history + communication
    return ScoreCard(
        total=total,
        grade=_grade(total),
        history_points=history,
        history_max=HISTORY_MAX,
        communication_points=communication,
        communication_max=COMMUNICATION_MAX,
        confirmed_weight=confirmed_weight,
        total_weight=total_weight,
        items=tuple(items),
        missed_key_areas=tuple(MissedKeyArea(topic_label=lbl, weight=3) for lbl in missed_labels),
        turns=len(path),
        final_trust=trust,
        final_rapport=rapport,
    )
