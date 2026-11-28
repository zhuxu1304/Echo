"""OpenAI-backed classifier, generator and verifier."""

from __future__ import annotations

from app.case.models import Case
from app.case.persona import SIGNALS
from app.engine.ports import GenerationContext, LLMError
from app.engine.types import Classification, GenerationResult, HistoryTurn, Verification
from app.llm import prompts
from app.llm.openai_json import JsonLLM, object_schema, string_array


# open_question, leading, stacked and repeat are decided by the program (app/engine/relationship.py)
_CLASSIFIER_SIGNALS = [s for s in SIGNALS if s not in ("repeat", "open_question", "leading", "stacked")]


def _bool_field(data: dict[str, object], field: str) -> bool:
    """Strict boolean: json_object mode only guarantees JSON, not field types.

    A missing flag means False; any non-boolean value is rejected (retry/fallback).
    """
    value = data.get(field)
    if value is None:
        return False
    if not isinstance(value, bool):
        raise LLMError(f"Field '{field}' must be a boolean, got {type(value).__name__}")
    return value


def _optional_str(data: dict[str, object], field: str) -> str:
    value = data.get(field)
    if value is None:
        return ""
    if not isinstance(value, str):
        raise LLMError(f"Field '{field}' must be a string, got {type(value).__name__}")
    return value


def _str_tuple(value: object, field: str) -> tuple[str, ...]:
    if value is None:  # json_object mode: a missing list is treated as empty
        return ()
    if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
        raise LLMError(f"Field '{field}' must be a list of strings")
    return tuple(dict.fromkeys(value))  # de-duplicate, keep order


class OpenAIClassifier:
    def __init__(self, llm: JsonLLM, model: str) -> None:
        self._llm = llm
        self._model = model

    async def classify(
        self, case: Case, utterance: str, history: tuple[HistoryTurn, ...]
    ) -> Classification:
        topic_ids = list(case.all_topic_ids())
        schema = object_schema(
            {
                "topics": string_array(topic_ids),
                "empathy": {"type": "boolean"},
                "needs_clarification": {"type": "boolean"},
                "note": {"type": "string"},
                "signals": string_array(_CLASSIFIER_SIGNALS),
                "jargon_terms": string_array(),
            }
        )
        data, usage = await self._llm.complete(
            model=self._model,
            system=prompts.classifier_system(case),
            user=prompts.classifier_user(case, utterance, history),
            schema_name="classification",
            schema=schema,
            temperature=0.0,
        )
        known = set(topic_ids)
        topics = tuple(t for t in _str_tuple(data.get("topics"), "topics") if t in known)
        signals = tuple(
            s for s in _str_tuple(data.get("signals"), "signals") if s in _CLASSIFIER_SIGNALS
        )
        empathy = _bool_field(data, "empathy") or "empathy" in signals
        return Classification(
            topics=topics,
            empathy=empathy,
            needs_clarification=_bool_field(data, "needs_clarification"),
            note=_optional_str(data, "note"),
            signals=signals,
            jargon_terms=_str_tuple(data.get("jargon_terms"), "jargon_terms"),
            usage=usage,
        )


class OpenAIGenerator:
    def __init__(self, llm: JsonLLM, model: str) -> None:
        self._llm = llm
        self._model = model

    async def generate(self, ctx: GenerationContext, feedback: str | None) -> GenerationResult:
        schema = object_schema({"reply": {"type": "string"}, "used_fact_ids": string_array()})
        data, usage = await self._llm.complete(
            model=self._model,
            system=prompts.generator_system(ctx),
            user=prompts.generator_user(ctx, feedback),
            schema_name="patient_reply",
            schema=schema,
            temperature=0.8,
        )
        reply = data.get("reply")
        if not isinstance(reply, str) or not reply.strip():
            raise LLMError("Generator returned an empty or non-string reply")
        reply = reply.strip()
        used = _str_tuple(data.get("used_fact_ids"), "used_fact_ids")
        # Invented ids carry no meaning; the verifier still audits the reply text.
        return GenerationResult(reply=reply, used_fact_ids=_known(ctx, used), usage=usage)


class OpenAIVerifier:
    def __init__(self, llm: JsonLLM, model: str) -> None:
        self._llm = llm
        self._model = model

    async def verify(
        self, ctx: GenerationContext, reply: str, claimed: tuple[str, ...]
    ) -> Verification:
        schema = object_schema(
            {
                "claim_checks": {
                    "type": "array",
                    "items": object_schema(
                        {
                            "fact_id": {"type": "string"},
                            "reason": {"type": "string"},
                            "conveyed": {"type": "boolean"},
                        }
                    ),
                },
                "leaked_fact_ids": string_array(),
                "contradictions": string_array(),
                "fabrications": string_array(),
            }
        )
        earlier = tuple(t.patient for t in ctx.history)
        try:
            data, usage = await self._llm.complete(
                model=self._model,
                system=prompts.verifier_system(ctx.case),
                user=prompts.verifier_user(ctx, reply, earlier, claimed),
                schema_name="verification",
                schema=schema,
                temperature=0.0,
            )
            reasons = _dispute_reasons(data.get("claim_checks"), claimed)
            return Verification(
                disputed_fact_ids=tuple(reasons),
                dispute_reasons=reasons,
                leaked_fact_ids=_known(ctx, _str_tuple(data.get("leaked_fact_ids"), "l")),
                contradictions=_str_tuple(data.get("contradictions"), "contradictions"),
                fabrications=_str_tuple(data.get("fabrications"), "fabrications"),
                usage=usage,
            )
        except LLMError as exc:
            # Degrade gracefully: the program-level subset check still applies.
            return Verification(checked=False, error=str(exc))


def _dispute_reasons(checks: object, claimed: tuple[str, ...]) -> dict[str, str]:
    """Claimed fact id -> reason, for every claim the verifier says is NOT conveyed."""
    if checks is None:
        return {}
    if not isinstance(checks, list):
        raise LLMError("Field 'claim_checks' must be a list")
    disputed: dict[str, str] = {}
    for check in checks:
        if not isinstance(check, dict):
            raise LLMError("Each claim check must be an object")
        fact_id = check.get("fact_id")
        if fact_id in claimed and check.get("conveyed") is False:
            disputed[str(fact_id)] = str(check.get("reason", ""))
    return disputed


def _known(ctx: GenerationContext, ids: tuple[str, ...]) -> tuple[str, ...]:
    return tuple(i for i in ids if ctx.case.has_fact(i))
