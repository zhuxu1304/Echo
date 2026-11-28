"""Teaching debrief for one branch: what went well, what to improve, and why.

Deterministic and grounded in the stored turns (signals, disclosures, trust
changes), so every point can link to the exact turn it is about.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Literal

from pydantic import BaseModel, ConfigDict

from app.analysis.coaching import MISSED, PROBLEMS, SEVERITY, STRENGTHS, Advice
from app.analysis.coverage import MissingStatus, missing_subtopics
from app.analysis.diagnosis import DiagnosisResult, Outcome, decide_outcome, grade_diagnosis
from app.analysis.semantic_diagnosis import SemanticJudgement
from app.analysis.scoring import SIGNAL_LABELS, ScoreCard, score_branch
from app.case.models import Case, Persona
from app.engine.types import ExchangeRecord

Kind = Literal["strength", "improve", "info"]


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True)


class Coaching(_Frozen):
    kind: Kind
    title: str
    detail: str
    tip: str = ""
    example: str = ""
    turns: tuple[int, ...] = ()
    exchange_id: str | None = None  # first turn it refers to
    quote: str = ""  # what the student said there


class TopicHint(_Frozen):
    label: str
    group_label: str
    status: MissingStatus
    hint: str
    key: bool  # contains a high-weight fact


class TurnCoaching(_Frozen):
    exchange_id: str
    turn_number: int
    trust_change: int
    rapport_change: int
    notes: tuple[Coaching, ...]


class RelationshipArc(_Frozen):
    start_trust: int
    start_rapport: int
    end_trust: int
    end_rapport: int
    biggest_drop: Coaching | None = None
    biggest_gain: Coaching | None = None


class CaseTeaching(_Frozen):
    working_diagnosis: str
    summary: str
    evidence: tuple[str, ...]


class Debrief(_Frozen):
    outcome: Literal["completed", "walked_out", "not_started"]
    headline: str
    summary: str
    total: int
    grade: str
    strengths: tuple[Coaching, ...]
    improvements: tuple[Coaching, ...]
    missed_topics: tuple[TopicHint, ...]
    next_steps: tuple[str, ...]
    arc: RelationshipArc
    turns: tuple[TurnCoaching, ...]
    teaching: CaseTeaching
    # Set once the attempt is finished: how the diagnosis was graded, and whether the game was won.
    diagnosis: DiagnosisResult | None = None
    result: Outcome | None = None


def _signals(ex: ExchangeRecord) -> tuple[str, ...]:
    return ex.relationship.signals if ex.relationship else ex.classification.signals


def _occurrences(path: Sequence[ExchangeRecord], signal: str) -> list[tuple[int, ExchangeRecord]]:
    return [(i, ex) for i, ex in enumerate(path, start=1) if signal in _signals(ex)]


def _from_advice(kind: Kind, advice: Advice, hits: list[tuple[int, ExchangeRecord]]) -> Coaching:
    first = hits[0][1] if hits else None
    return Coaching(
        kind=kind, title=advice.title, detail=advice.why, tip=advice.tip, example=advice.example,
        turns=tuple(i for i, _ in hits), exchange_id=first.id if first else None,
        quote=first.student_text if first else "",
    )


def _strengths(path: Sequence[ExchangeRecord], card: ScoreCard) -> list[Coaching]:
    found = [_from_advice("strength", advice, hits)
             for signal, advice in STRENGTHS.items() if (hits := _occurrences(path, signal))]
    share = card.confirmed_weight / card.total_weight if card.total_weight else 0
    if share >= 0.6:
        found.append(Coaching(kind="strength", title="You gathered most of the important history",
                              detail=f"You uncovered {round(share * 100)}% of the weighted case information."))
    if path and card.final_trust >= 65 and card.final_rapport >= 60:
        found.append(Coaching(kind="strength", title="The patient trusted you by the end",
                              detail="High trust is what made the patient willing to share sensitive details."))
    return found


def _withheld_anywhere(path: Sequence[ExchangeRecord]) -> bool:
    return any(ex.disclosure.withheld for ex in path)


def _missed_practices(path: Sequence[ExchangeRecord]) -> dict[str, Coaching]:
    seen = {s for ex in path for s in _signals(ex)}
    rules = {
        "introduction": True,
        "open_question": True,
        "empathy": len(path) >= 3,
        "summary": len(path) >= 5,
        "explanation": _withheld_anywhere(path),
    }
    return {f"missed:{signal}": _from_advice("improve", MISSED[signal], [])
            for signal, applies in rules.items() if applies and signal not in seen}


def _improvements(path: Sequence[ExchangeRecord]) -> list[Coaching]:
    found = {signal: _from_advice("improve", advice, hits)
             for signal, advice in PROBLEMS.items() if (hits := _occurrences(path, signal))}
    found |= _missed_practices(path) if path else {}
    return [found[key] for key in SEVERITY if key in found]


def _topic_hints(case: Case, path: Sequence[ExchangeRecord]) -> list[TopicHint]:
    key_topics = {f.topic for f in case.facts if f.weight == 3}
    hints: list[TopicHint] = []
    for group in case.topics:
        for missing in missing_subtopics(case, group, path):
            sub = next(s for s in group.subtopics if s.id == missing.topic_id)
            hint = {
                "not_asked": f"Ask about: {sub.description.rstrip('.')}.",
                "asked_broadly": f"You touched on {group.label.lower()} but never asked specifically about this.",
                "asked_not_disclosed": "You asked, but the patient held back. Build trust first "
                                       "(acknowledge feelings, explain why you ask), then ask again.",
            }[missing.status]
            hints.append(TopicHint(label=missing.label, group_label=group.label, status=missing.status,
                                   hint=hint, key=missing.topic_id in key_topics))
    return sorted(hints, key=lambda h: not h.key)


def _deltas(ex: ExchangeRecord) -> tuple[int, int]:
    rel = ex.relationship
    if rel is None:
        return 0, 0
    return rel.trust_after - rel.trust_before, rel.rapport_after - rel.rapport_before


def _label(signal: str) -> str:
    """What the student did, e.g. 'used medical jargon'."""
    label = SIGNAL_LABELS.get(signal, signal.replace("_", " "))
    return label[0].lower() + label[1:]


def _arc(path: Sequence[ExchangeRecord], initial: tuple[int, int], card: ScoreCard) -> RelationshipArc:
    changes = [(sum(_deltas(ex)), i, ex) for i, ex in enumerate(path, start=1)]
    drop = min(changes, key=lambda c: c[0], default=None)
    gain = max(changes, key=lambda c: c[0], default=None)

    def note(change: tuple[int, int, ExchangeRecord] | None, kind: Kind, verb: str) -> Coaching | None:
        if change is None or (change[0] >= 0 if kind == "improve" else change[0] <= 0):
            return None
        amount, turn, ex = change
        causes = ", ".join(_label(s) for s in _signals(ex)) or "the way the question was asked"
        return Coaching(kind=kind, title=f"Turn {turn}: trust and rapport {verb} by {abs(amount)}",
                        detail=f"Why: {causes}.", turns=(turn,), exchange_id=ex.id, quote=ex.student_text)

    return RelationshipArc(
        start_trust=initial[0], start_rapport=initial[1],
        end_trust=card.final_trust, end_rapport=card.final_rapport,
        biggest_drop=note(drop, "improve", "fell"), biggest_gain=note(gain, "strength", "rose"),
    )


def turn_notes(case: Case, persona: Persona, ex: ExchangeRecord) -> tuple[Coaching, ...]:
    """Coach's margin notes for one turn: what worked, what did not, what the patient held back."""
    notes = [Coaching(kind="strength", title=STRENGTHS[s].title, detail=STRENGTHS[s].why)
             for s in _signals(ex) if s in STRENGTHS]
    notes += [Coaching(kind="improve", title=PROBLEMS[s].title, detail=PROBLEMS[s].why,
                       tip=PROBLEMS[s].tip, example=PROBLEMS[s].example)
              for s in _signals(ex) if s in PROBLEMS]
    if ex.disclosure.withheld:
        topics = ", ".join(dict.fromkeys(case.topic_label(case.fact(f).topic) for f in ex.disclosure.withheld))
        notes.append(Coaching(
            kind="info", title=f"The patient held something back ({topics})",
            detail=f"Trust was not high enough yet for this {persona.label.lower()} patient to share it.",
            tip="Acknowledge how they feel or explain why you need to know, then come back to it."))
    if ex.disclosure.deferred:
        topics = ", ".join(dict.fromkeys(case.topic_label(case.fact(f).topic) for f in ex.disclosure.deferred))
        notes.append(Coaching(
            kind="info", title="A broad question got a broad answer",
            detail=f"Details on {topics} need a specific follow-up question.",
            tip="Follow an open question with targeted ones (the 'cone' technique)."))
    if ex.classification.needs_clarification:
        notes.append(Coaching(kind="info", title="The patient did not understand the question",
                              detail="Unclear or ambiguous questions lead to vague answers.",
                              tip="Rephrase in simpler words, one idea per question."))
    if ex.walked_out:
        notes.append(Coaching(kind="improve", title="The patient walked out here",
                              detail="Trust and rapport fell so low that the patient ended the consultation."))
    return tuple(notes)


def _headline(case: Case, card: ScoreCard, path: Sequence[ExchangeRecord]) -> tuple[str, str]:
    name = case.patient.name.split()[0]
    if not path:
        return "not_started", "No conversation yet: greet the patient to begin."
    if path[-1].walked_out:
        return "walked_out", f"{name} walked out at turn {len(path)}: the relationship broke down."
    headlines = {
        "Excellent": f"Excellent consultation: {name} felt heard and you took a thorough history.",
        "Good": "Good consultation: a solid history with room to polish.",
        "Satisfactory": "A fair start: you learned the basics, but important parts are missing.",
        "Needs practice": f"Keep practising: much of {name}'s story is still untold.",
    }
    return "completed", headlines[card.grade]


def _summary(card: ScoreCard, strengths: list[Coaching], improvements: list[Coaching],
             hints: list[TopicHint], initial: tuple[int, int]) -> str:
    share = round(100 * card.confirmed_weight / card.total_weight) if card.total_weight else 0
    parts = [f"In {card.turns} turn{'s' if card.turns != 1 else ''} you uncovered {share}% of the key history "
             f"(score {card.total}/100)."]
    if strengths:
        parts.append(f"Your strongest point: {strengths[0].title[0].lower()}{strengths[0].title[1:]}.")
    if improvements:
        parts.append(f"Most important to work on: {improvements[0].title[0].lower()}{improvements[0].title[1:]}.")
    key_missing = [h.label.lower() for h in hints if h.key][:3]
    if key_missing:
        parts.append(f"Key areas still open: {', '.join(key_missing)}.")
    parts.append(f"Trust went from {initial[0]} to {card.final_trust}, rapport from {initial[1]} to {card.final_rapport}.")
    return " ".join(parts)


def _next_steps(improvements: list[Coaching], hints: list[TopicHint]) -> tuple[str, ...]:
    steps = [i.tip for i in improvements if i.tip][:2]
    key = [h for h in hints if h.key]
    if key:
        steps.append(f"Ask specifically about {', '.join(h.label.lower() for h in key[:3])}.")
    return tuple(steps)


def build_debrief(
    case: Case, persona: Persona, path: Sequence[ExchangeRecord], initial: tuple[int, int],
    finished: bool = False, diagnosis: str | None = None, semantic: SemanticJudgement | None = None,
) -> Debrief:
    card = score_branch(case, path, initial)
    strengths = _strengths(path, card)
    improvements = _improvements(path)
    hints = _topic_hints(case, path)
    outcome, headline = _headline(case, card, path)
    graded = grade_diagnosis(case, diagnosis, semantic) if finished else None
    result = decide_outcome(card.total, graded, bool(path) and path[-1].walked_out) if graded else None
    summary = _summary(card, strengths, improvements, hints, initial) if path else headline
    if graded and result:
        named = f"You diagnosed: {graded.submitted}. " if graded.submitted else ""
        summary = f"{named}{graded.feedback} {summary}"
    return Debrief(
        outcome=outcome,
        headline=headline,
        summary=summary,
        total=card.total,
        grade=card.grade,
        strengths=tuple(strengths),
        improvements=tuple(improvements),
        missed_topics=tuple(hints),
        next_steps=_next_steps(improvements, hints),
        arc=_arc(path, initial, card),
        turns=tuple(
            TurnCoaching(exchange_id=ex.id, turn_number=i, trust_change=_deltas(ex)[0],
                         rapport_change=_deltas(ex)[1], notes=turn_notes(case, persona, ex))
            for i, ex in enumerate(path, start=1)
        ),
        teaching=CaseTeaching(working_diagnosis=case.working_diagnosis, summary=case.summary.strip(),
                              evidence=tuple(e.strip() for e in case.evidence)),
        diagnosis=graded,
        result=result,
    )
