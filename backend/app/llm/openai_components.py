"""OpenAI-backed classifier, generator and verifier."""

from __future__ import annotations

from app.case.models import Case
from app.case.persona import SIGNALS
from app.engine.ports import GenerationContext, LLMError
from app.engine.types import Classification, GenerationResult, HistoryTurn, Verification
from app.llm import prompts
from app.llm.openai_json import JsonLLM, object_schema, string_array


_CLASSIFIER_SIGNALS = [s for s in SIGNALS if s != "repeat"]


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
            }
        )
        data = await self._llm.complete(
            model=self._model,
            system=prompts.CLASSIFIER_SYSTEM,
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
        empathy = bool(data.get("empathy")) or "empathy" in signals
        return Classification(
            topics=topics,
            empathy=empathy,
            needs_clarification=bool(data.get("needs_clarification")),
            note=str(data.get("note", "")),
            signals=signals,
        )


class OpenAIGenerator:
    def __init__(self, llm: JsonLLM, model: str) -> None:
        self._llm = llm
        self._model = model

    async def generate(self, ctx: GenerationContext, feedback: str | None) -> GenerationResult:
        schema = object_schema({"reply": {"type": "string"}, "used_fact_ids": string_array()})
        data = await self._llm.complete(
            model=self._model,
            system=prompts.generator_system(ctx),
            user=prompts.generator_user(ctx, feedback),
            schema_name="patient_reply",
            schema=schema,
            temperature=0.8,
        )
        reply = str(data.get("reply", "")).strip()
        if not reply:
            raise LLMError("Generator returned an empty reply")
        used = _str_tuple(data.get("used_fact_ids"), "used_fact_ids")
        # Invented ids carry no meaning; the verifier still audits the reply text.
        return GenerationResult(reply=reply, used_fact_ids=_known(ctx, used))


class OpenAIVerifier:
    def __init__(self, llm: JsonLLM, model: str) -> None:
        self._llm = llm
        self._model = model

    async def verify(
        self, ctx: GenerationContext, reply: str, claimed: tuple[str, ...]
    ) -> Verification:
        schema = object_schema(
            {
                "disputed_fact_ids": string_array(),
                "leaked_fact_ids": string_array(),
                "contradictions": string_array(),
                "fabrications": string_array(),
            }
        )
        earlier = tuple(t.patient for t in ctx.history)
        try:
            data = await self._llm.complete(
                model=self._model,
                system=prompts.VERIFIER_SYSTEM,
                user=prompts.verifier_user(ctx, reply, earlier, claimed),
                schema_name="verification",
                schema=schema,
                temperature=0.0,
            )
            disputed = _str_tuple(data.get("disputed_fact_ids"), "disputed_fact_ids")
            return Verification(
                disputed_fact_ids=tuple(i for i in disputed if i in claimed),
                leaked_fact_ids=_known(ctx, _str_tuple(data.get("leaked_fact_ids"), "l")),
                contradictions=_str_tuple(data.get("contradictions"), "contradictions"),
                fabrications=_str_tuple(data.get("fabrications"), "fabrications"),
            )
        except LLMError as exc:
            # Degrade gracefully: the program-level subset check still applies.
            return Verification(checked=False, error=str(exc))


def _known(ctx: GenerationContext, ids: tuple[str, ...]) -> tuple[str, ...]:
    return tuple(i for i in ids if ctx.case.has_fact(i))
