"""OpenAI adapters tested against a fake client (no network)."""

from __future__ import annotations

import json
from types import SimpleNamespace
from typing import Any

import httpx
import pytest
from openai import APIConnectionError

from app.engine.ports import GenerationContext, LLMError
from app.engine.types import Classification, HistoryTurn
from app.llm.openai_components import OpenAIClassifier, OpenAIGenerator, OpenAIVerifier
from app.llm.openai_json import JsonLLM


class FakeCompletions:
    def __init__(self, contents: list[Any]) -> None:
        self._contents = contents
        self.calls: list[dict[str, Any]] = []

    async def create(self, **kwargs: Any):
        self.calls.append(kwargs)
        item = self._contents[len(self.calls) - 1]
        if isinstance(item, Exception):
            raise item
        content = item if isinstance(item, str) or item is None else json.dumps(item)
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=content))])


def fake_llm(*contents: Any, mode: str = "json_schema") -> tuple[JsonLLM, FakeCompletions]:
    completions = FakeCompletions(list(contents))
    client = SimpleNamespace(chat=SimpleNamespace(completions=completions))
    return JsonLLM(client, mode), completions  # type: ignore[arg-type]


async def test_json_object_mode_puts_schema_in_prompt(case):
    llm, calls = fake_llm(
        {"topics": ["smoking.status"], "empathy": False, "needs_clarification": False, "note": ""},
        mode="json_object",
    )
    result = await OpenAIClassifier(llm, "deepseek-flash").classify(case, "Do you smoke?", ())
    assert result.topics == ("smoking.status",)
    call = calls.calls[0]
    assert call["response_format"] == {"type": "json_object"}
    system = call["messages"][0]["content"]
    assert "json object" in system and '"needs_clarification"' in system
    assert '"smoking.amount"' in system  # enum of allowed topics is spelled out
    assert "TOPIC CATALOGUE" in system
    assert call["temperature"] == 0.0


async def test_json_object_mode_tolerates_missing_lists(case, downplayer):
    llm, _ = fake_llm({"reply": "Now and then."}, mode="json_object")
    result = await OpenAIGenerator(llm, "deepseek-flash").generate(context(case, downplayer), None)
    assert result.reply == "Now and then." and result.used_fact_ids == ()


async def test_blank_content_is_treated_as_empty():
    llm, _ = fake_llm("    ", mode="json_object")
    with pytest.raises(LLMError, match="no content"):
        await llm.complete(model="m", system="s", user="u", schema_name="t", schema={})


def context(case, persona, **overrides) -> GenerationContext:
    base = dict(
        case=case,
        persona=persona,
        utterance="Do you smoke?",
        history=(HistoryTurn(student="Hi", patient="Hello, doctor."),),
        classification=Classification(topics=("smoking.status",)),
        allowed_new=(case.fact("smoking_status"),),
        already_said=(case.fact("visit_wife"),),
        withheld=(case.fact("ice_concern_licence"),),
        reasons={"smoking_status": "asked specifically about smoking.status"},
    )
    base.update(overrides)
    return GenerationContext(**base)


async def test_classifier_uses_strict_schema_and_drops_unknown_topics(case):
    llm, calls = fake_llm(
        {"topics": ["smoking.status", "made.up"], "empathy": True, "needs_clarification": False, "note": "n"}
    )
    result = await OpenAIClassifier(llm, "gpt-4.1-mini").classify(case, "Do you smoke?", ())
    assert result.topics == ("smoking.status",)
    assert result.empathy is True
    call = calls.calls[0]
    schema = call["response_format"]["json_schema"]
    assert schema["strict"] is True
    assert "smoking.amount" in schema["schema"]["properties"]["topics"]["items"]["enum"]
    assert call["temperature"] == 0.0
    assert "TOPIC CATALOGUE" in call["messages"][0]["content"]  # static prefix -> cacheable
    assert "TOPIC CATALOGUE" not in call["messages"][1]["content"]


async def test_generator_prompt_contains_only_permitted_facts(case, downplayer):
    llm, calls = fake_llm({"reply": "Now and then.", "used_fact_ids": ["smoking_status", "smoking_status"]})
    result = await OpenAIGenerator(llm, "gpt-5-mini").generate(context(case, downplayer), "fix it")
    assert result.reply == "Now and then."
    assert result.used_fact_ids == ("smoking_status",)
    call = calls.calls[0]
    user = call["messages"][1]["content"]
    assert "smoking_status" in user and "visit_wife" in user
    assert 'how you say it: "Now and then."' in user  # persona phrasing, not the neutral one
    assert "smoking_amount" not in user  # never shown to the generator
    assert "TOPICS YOU KEEP VAGUE FOR NOW:\n(none)" in user
    assert "- Patient perspective: Concerns" in user  # withheld topic label only
    assert "licence" not in user.lower()  # ...not the withheld fact's content
    assert "REJECTED: fix it" in user
    assert "temperature" not in call  # reasoning models reject temperature
    assert "Peter Brandt" in call["messages"][0]["content"]


async def test_generator_rejects_empty_reply(case, downplayer):
    llm, _ = fake_llm({"reply": "  ", "used_fact_ids": []})
    with pytest.raises(LLMError, match="empty or non-string reply"):
        await OpenAIGenerator(llm, "m").generate(context(case, downplayer), None)


async def test_verifier_parses_and_marks_statuses(case, downplayer):
    llm, calls = fake_llm(
        {
            "claim_checks": [
                {"fact_id": "smoking_status", "reason": "no smoking mentioned", "conveyed": False},
                {"fact_id": "not_claimed", "reason": "x", "conveyed": False},
            ],
            "leaked_fact_ids": [],
            "contradictions": [],
            "fabrications": ["mentions asthma"],
        }
    )
    v = await OpenAIVerifier(llm, "m").verify(
        context(case, downplayer), "Asthma too.", ("smoking_status",)
    )
    assert v.checked and not v.ok
    assert v.disputed_fact_ids == ("smoking_status",)  # only claimed ids can be disputed
    assert v.dispute_reasons == {"smoking_status": "no smoking mentioned"}
    user = calls.calls[0]["messages"][1]["content"]
    assert "ALLOWED_NEW: smoking_status" in user
    assert "ALREADY_SAID: visit_wife" in user
    assert "NOT_ALLOWED: every other case fact" in user
    sys_prompt = calls.calls[0]["messages"][0]["content"]
    assert "- smoking_amount: About 20 cigarettes per day." in sys_prompt  # full case, no status
    assert "CLAIMED FACTS (the reply says it conveys these): smoking_status" in user
    system = calls.calls[0]["messages"][0]["content"]
    assert "COMPLETE history" in system and "never had a stroke" in system


async def test_verifier_degrades_on_llm_failure(case, downplayer):
    llm, _ = fake_llm("not json")
    v = await OpenAIVerifier(llm, "m").verify(context(case, downplayer), "x", ())
    assert v.checked is False and "invalid JSON" in v.error


@pytest.mark.parametrize(
    "content, message",
    [
        (None, "no content"),
        ("[1, 2]", "non-object"),
        (APIConnectionError(request=httpx.Request("POST", "https://x")), "failed"),
    ],
)
async def test_json_llm_error_mapping(content, message):
    llm, _ = fake_llm(content)
    with pytest.raises(LLMError, match=message):
        await llm.complete(model="m", system="s", user="u", schema_name="t", schema={})


async def test_classifier_rejects_malformed_topics(case):
    llm, _ = fake_llm({"topics": "smoking", "empathy": False, "needs_clarification": False, "note": ""})
    with pytest.raises(LLMError, match="list of strings"):
        await OpenAIClassifier(llm, "m").classify(case, "x", ())


async def test_generator_lists_deferred_topics_by_label_only(case, downplayer):
    llm, calls = fake_llm({"reply": "Nothing special.", "used_fact_ids": []})
    ctx = context(
        case,
        downplayer,
        classification=Classification(topics=("meds",)),
        allowed_new=(),
        deferred=(case.fact("meds_current"), case.fact("meds_name")),
    )
    await OpenAIGenerator(llm, "m").generate(ctx, None)
    user = calls.calls[0]["messages"][1]["content"]
    assert "TOPICS YOU KEEP VAGUE FOR NOW:\n- Medications: Regular medication\n- Medications: Name and dose" in user
    assert "amlodipine" not in user.lower()


async def test_verifier_keeps_conveyed_claims(case, downplayer):
    llm, calls = fake_llm(
        {
            "claim_checks": [{"fact_id": "smoking_status", "reason": "says he smokes", "conveyed": True}],
            "leaked_fact_ids": [],
            "contradictions": [],
            "fabrications": [],
        }
    )
    v = await OpenAIVerifier(llm, "m").verify(context(case, downplayer), "Now and then.", ("smoking_status",))
    assert v.ok and v.disputed_fact_ids == ()
    system = calls.calls[0]["messages"][0]["content"]
    assert 'reply "Now and then."' in system  # the worked example is in the prompt
    items = calls.calls[0]["response_format"]["json_schema"]["schema"]["properties"]["claim_checks"]["items"]
    assert list(items["properties"]) == ["fact_id", "reason", "conveyed"]  # reason before verdict


async def test_verifier_rejects_malformed_claim_checks(case, downplayer):
    llm, _ = fake_llm({"claim_checks": "nope", "leaked_fact_ids": [], "contradictions": [], "fabrications": []})
    v = await OpenAIVerifier(llm, "m").verify(context(case, downplayer), "x", ("smoking_status",))
    assert v.checked is False and "claim_checks" in v.error
