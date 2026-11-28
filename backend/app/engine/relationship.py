"""Trust and rapport: deterministic updates from communication signals.

trust   (0-100) gates disclosure of sensitive / L3 facts.
rapport (0-100) shapes tone and willingness to volunteer.
Both are replayed along the branch path, so forks stay isolated.
"""

from __future__ import annotations

from app.case.models import Case
from app.case.persona import SIGNAL_CAPS, SIGNALS, Persona
from app.engine.question_form import is_open_question
from app.engine.state import BranchState
from app.engine.types import Classification, RelationshipUpdate

REPEAT = "repeat"
OPEN_QUESTION = "open_question"


def _clamp(value: int) -> int:
    return max(0, min(100, value))


def detect_repeat(case: Case, classification: Classification, state: BranchState) -> bool:
    """True if the student specifically re-asks something that was already fully answered."""
    for topic in classification.topics:
        if not case.is_subtopic(topic):
            continue
        facts = case.facts_on_topic(topic)
        if facts and all(f.id in state.disclosed for f in facts):
            return True
    return False


def turn_signals(
    case: Case, classification: Classification, state: BranchState, utterance: str = ""
) -> tuple[str, ...]:
    """Classifier signals, refined by deterministic program checks (open question, repeat)."""
    signals = [
        s for s in classification.signals if s in SIGNALS and s not in (REPEAT, OPEN_QUESTION)
    ]
    if is_open_question(utterance):
        signals.append(OPEN_QUESTION)
    if classification.empathy and "empathy" not in signals:
        signals.append("empathy")
    if detect_repeat(case, classification, state):
        signals.append(REPEAT)
    return tuple(dict.fromkeys(signals))


def update_relationship(
    persona: Persona, signals: tuple[str, ...], state: BranchState
) -> RelationshipUpdate:
    deltas: dict[str, tuple[int, int]] = {}
    for signal in signals:
        cap = SIGNAL_CAPS.get(signal)
        if cap is not None and state.signal_counts.get(signal, 0) >= cap:
            deltas[signal] = (0, 0)  # positive signal already used up in this branch
            continue
        deltas[signal] = persona.weight_of(signal)
    trust_change = sum(d[0] for d in deltas.values())
    rapport_change = sum(d[1] for d in deltas.values())
    return RelationshipUpdate(
        signals=signals,
        deltas=deltas,
        trust_before=state.trust,
        trust_after=_clamp(state.trust + trust_change),
        rapport_before=state.rapport,
        rapport_after=_clamp(state.rapport + rapport_change),
    )


def trust_band(trust: int) -> str:
    if trust < 40:
        return "guarded: keep answers short and give no extra detail"
    if trust <= 65:
        return "neutral: answer what is asked"
    return "trusting: open and cooperative"


def rapport_band(rapport: int) -> str:
    if rapport < 35:
        return "cool and curt: do not volunteer anything, minimal small talk"
    if rapport <= 65:
        return "polite"
    return "warm: friendly, may volunteer optional facts and chat a little"
