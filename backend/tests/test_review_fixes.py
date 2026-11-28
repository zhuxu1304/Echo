"""Regression tests for the Copilot review on PR #1 (strict LLM fields, offline first run)."""

from __future__ import annotations

import pytest

from app.config import BACKEND_DIR, load_settings
from app.engine.ports import LLMError
from app.llm.openai_components import OpenAIClassifier, OpenAIGenerator
from tests.test_openai_components import context, fake_llm

_ENV_VARS = (
    "LLM_MODE", "OPENAI_API_KEY", "DEEPSEEK_API_KEY", "DEEPSEEK_MODEL", "DEEPSEEK_BASE_URL",
    "MODEL_CLASSIFIER", "MODEL_GENERATOR", "MODEL_VERIFIER", "HISTORY_TURNS",
)


def test_copied_env_example_starts_in_offline_mock_mode(monkeypatch):
    # README: "cp backend/.env.example backend/.env" with no keys must still start.
    for name in _ENV_VARS:
        monkeypatch.delenv(name, raising=False)
    settings = load_settings(env_file=BACKEND_DIR / ".env.example")
    assert settings.llm_mode == "mock"


def _classification(**overrides):
    base = {"topics": ["smoking.status"], "empathy": False, "needs_clarification": False,
            "note": "", "signals": [], "jargon_terms": []}
    base.update(overrides)
    return base


@pytest.mark.parametrize("field", ["empathy", "needs_clarification"])
@pytest.mark.parametrize("bad", ["false", 1, 0, "yes"])
async def test_classifier_rejects_non_boolean_flags(case, field, bad):
    llm, _ = fake_llm(_classification(**{field: bad}), mode="json_object")
    with pytest.raises(LLMError, match=f"'{field}' must be a boolean"):
        await OpenAIClassifier(llm, "m").classify(case, "Do you smoke?", ())


async def test_classifier_treats_missing_flags_as_false(case):
    data = _classification()
    del data["empathy"], data["needs_clarification"]
    llm, _ = fake_llm(data, mode="json_object")
    result = await OpenAIClassifier(llm, "m").classify(case, "Do you smoke?", ())
    assert result.empathy is False and result.needs_clarification is False


async def test_classifier_rejects_non_string_note(case):
    llm, _ = fake_llm(_classification(note=42), mode="json_object")
    with pytest.raises(LLMError, match="'note' must be a string"):
        await OpenAIClassifier(llm, "m").classify(case, "Do you smoke?", ())


@pytest.mark.parametrize("bad", [None, 123, ["Now and then."], {"text": "hi"}])
async def test_generator_rejects_non_string_reply(case, downplayer, bad):
    llm, _ = fake_llm({"reply": bad, "used_fact_ids": []}, mode="json_object")
    with pytest.raises(LLMError, match="empty or non-string reply"):
        await OpenAIGenerator(llm, "m").generate(context(case, downplayer), None)


async def test_generator_strips_valid_reply(case, downplayer):
    llm, _ = fake_llm({"reply": "  Now and then.  ", "used_fact_ids": []}, mode="json_object")
    result = await OpenAIGenerator(llm, "m").generate(context(case, downplayer), None)
    assert result.reply == "Now and then."
