"""Orchestrates one turn: classify -> disclose -> generate -> verify (-> retry)."""

from __future__ import annotations

import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from app.case.models import Case, Persona
from app.engine.disclosure import decide, recap_only
from app.engine.emotion import walks_out
from app.engine.ports import Classifier, GenerationContext, Generator, Verifier
from app.engine.question_form import is_confirmation_only
from app.engine.relationship import turn_signals, update_relationship
from app.engine.state import DEFAULT_INITIAL, build_state, recent_history
from app.engine.types import Attempt, CallUsage, ExchangeRecord, RelationshipUpdate, TurnOutcome, Verification

FALLBACK_REPLY = "Sorry, doctor, I lost my train of thought. What was the question?"
CandidatePreview = Callable[[GenerationContext, RelationshipUpdate, str], Callable[[], None]]


@dataclass(frozen=True)
class PipelineComponents:
    classifier: Classifier
    generator: Generator
    verifier: Verifier


@dataclass(frozen=True)
class PipelineConfig:
    history_turns: int = 6
    max_attempts: int = 2


def _ms(start: float) -> int:
    return int((time.perf_counter() - start) * 1000)


async def run_turn(
    case: Case,
    persona: Persona,
    path: Sequence[ExchangeRecord],
    utterance: str,
    components: PipelineComponents,
    config: PipelineConfig = PipelineConfig(),
    initial: tuple[int, int] = DEFAULT_INITIAL,
    preview_candidate: CandidatePreview | None = None,
) -> TurnOutcome:
    """`initial` is the session's starting (trust, rapport)."""
    timings: dict[str, int] = {}
    started = time.perf_counter()
    history = recent_history(path, config.history_turns)

    t = time.perf_counter()
    classification = await components.classifier.classify(case, utterance, history)
    timings["classify"] = _ms(t)

    t = time.perf_counter()
    state = build_state(path, initial)
    relationship = update_relationship(
        persona, turn_signals(case, classification, state, utterance), state
    )
    disclosure = decide(case, persona, classification, state, trust=relationship.trust_after)
    if "summary" in relationship.signals and is_confirmation_only(utterance):
        disclosure = recap_only(disclosure)
    timings["disclose"] = _ms(t)

    usage: list[CallUsage] = [classification.usage] if classification.usage else []
    if walks_out(relationship):
        # Game over: the patient leaves with a fixed line and reveals nothing more.
        timings["total"] = _ms(started)
        return TurnOutcome(
            patient_text=persona.walkout_line,
            classification=classification,
            disclosure=disclosure.model_copy(update={"allowed_new": ()}),
            said_fact_ids=(),
            attempts=(),
            fallback_used=False,
            timings_ms=timings,
            relationship=relationship,
            usage=tuple(usage),
            walked_out=True,
        )

    ctx = GenerationContext(
        case=case,
        persona=persona,
        utterance=utterance,
        history=history,
        classification=classification,
        allowed_new=tuple(case.fact(i) for i in disclosure.allowed_new),
        already_said=tuple(f for f in case.facts if f.id in state.disclosed),
        withheld=tuple(case.fact(i) for i in disclosure.withheld),
        reasons=disclosure.reasons,
        deferred=tuple(case.fact(i) for i in disclosure.deferred),
        trust=relationship.trust_after,
        rapport=relationship.rapport_after,
        signals=relationship.signals,
    )
    attempts = await _generate_with_checks(ctx, components, config, timings, usage, relationship, preview_candidate)
    accepted = next((a for a in attempts if a.accepted), None)
    timings["total"] = _ms(started)

    return TurnOutcome(
        patient_text=accepted.reply if accepted else FALLBACK_REPLY,
        classification=classification,
        disclosure=disclosure,
        said_fact_ids=_said_facts(accepted, disclosure.allowed_new) if accepted else (),
        attempts=attempts,
        fallback_used=accepted is None,
        timings_ms=timings,
        relationship=relationship,
        usage=tuple(usage),
    )


async def _generate_with_checks(
    ctx: GenerationContext,
    components: PipelineComponents,
    config: PipelineConfig,
    timings: dict[str, int],
    usage: list[CallUsage],
    relationship: RelationshipUpdate,
    preview_candidate: CandidatePreview | None,
) -> tuple[Attempt, ...]:
    attempts: list[Attempt] = []
    feedback: str | None = None
    for n in range(1, config.max_attempts + 1):
        t = time.perf_counter()
        result = await components.generator.generate(ctx, feedback)
        if result.usage:
            usage.append(result.usage)
        timings[f"generate_{n}"] = _ms(t)

        # Unknown ids are ignored here (meaningless claims); known-but-unpermitted ids are leaks.
        illegal = tuple(
            i
            for i in result.used_fact_ids
            if ctx.case.has_fact(i) and i not in ctx.permitted_ids
        )
        t = time.perf_counter()
        discard_preview = preview_candidate(ctx, relationship, result.reply) if preview_candidate and not illegal else None
        accepted = False
        try:
            verification = await components.verifier.verify(ctx, result.reply, result.used_fact_ids)
            accepted = not illegal and verification.ok
        finally:
            if not accepted and discard_preview is not None:
                discard_preview()
        if verification.usage:
            usage.append(verification.usage)
        timings[f"verify_{n}"] = _ms(t)

        attempts.append(
            Attempt(
                reply=result.reply,
                used_fact_ids=result.used_fact_ids,
                illegal_fact_ids=illegal,
                verification=verification,
                accepted=accepted,
            )
        )
        if accepted:
            break
        feedback = _feedback(ctx, illegal, verification)
    return tuple(attempts)


def _feedback(ctx: GenerationContext, illegal: tuple[str, ...], v: Verification) -> str:
    problems: list[str] = []
    leaked = {i for i in set(illegal) | set(v.leaked_fact_ids) if ctx.case.has_fact(i)}
    if leaked:
        labels = ", ".join(sorted(ctx.case.topic_label(ctx.case.fact(i).topic) for i in leaked))
        problems.append(f"you revealed information you may not reveal yet ({labels})")
    problems.extend(f"contradiction: {c}" for c in v.contradictions)
    problems.extend(f"invented detail: {f}" for f in v.fabrications)
    return "; ".join(problems)


def _said_facts(attempt: Attempt, allowed_new: tuple[str, ...]) -> tuple[str, ...]:
    """Newly said facts = self-reported AND allowed AND not disputed by the verifier.

    The generator's claim stands unless the verifier actively disputes it, so a
    verifier that merely overlooks a fact (e.g. a pertinent negative) does not
    cause under-counting.
    """
    disputed = set(attempt.verification.disputed_fact_ids)
    legal = {i for i in attempt.used_fact_ids if i in allowed_new and i not in disputed}
    return tuple(i for i in allowed_new if i in legal)
