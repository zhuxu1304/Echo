from __future__ import annotations

from types import SimpleNamespace

import pytest

from app.analysis.usage import summarize
from app.engine.types import CallUsage
from app.llm.openai_json import JsonLLM
from app.llm.pricing import estimate_cost, estimate_realtime_cost, estimate_transcription_cost, price_for
from tests.conftest import make_exchange


def test_pricing_known_dated_and_unknown_models():
    assert price_for("gpt-4.1-mini") == price_for("gpt-4.1-mini-2025-04-14")
    assert price_for("deepseek-flash") is None
    # 1M fresh input + 1M output at gpt-4.1-mini prices
    assert estimate_cost("gpt-4.1-mini", 1_000_000, 0, 1_000_000) == pytest.approx(0.40 + 1.60)
    # cached tokens are billed at the cached rate
    assert estimate_cost("gpt-4.1-mini", 1_000_000, 1_000_000, 0) == pytest.approx(0.10)
    assert estimate_cost("unknown", 10, 0, 10) is None


def test_transcription_price_uses_measured_duration():
    assert estimate_transcription_cost("gpt-transcribe", 60) == pytest.approx(0.0045)
    assert estimate_transcription_cost("gpt-transcribe", 30) == pytest.approx(0.00225)
    assert estimate_transcription_cost("unknown", 60) is None
    with pytest.raises(ValueError):
        estimate_transcription_cost("gpt-transcribe", float("nan"))


def test_realtime_price_separates_text_audio_and_cached_tokens():
    tokens = dict(input_text=1000000, cached_text=500000, output_text=100000,
                  input_audio=200000, cached_audio=100000, output_audio=500000)
    # text: .30 + .03 + .24; audio: 1 + .03 + 10
    assert estimate_realtime_cost("gpt-realtime-2.1-mini", **tokens) == pytest.approx(11.60)
    assert estimate_realtime_cost("unknown", **tokens) is None
    with pytest.raises(ValueError):
        estimate_realtime_cost("gpt-realtime-2.1-mini", **(tokens | {"cached_text": 1000001}))


async def test_json_llm_reports_usage_including_cached_tokens():
    usage = SimpleNamespace(
        prompt_tokens=2000, completion_tokens=50,
        prompt_tokens_details=SimpleNamespace(cached_tokens=1500),
    )
    response = SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content='{"a": 1}'))], usage=usage
    )

    async def create(**_):
        return response

    client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
    data, call = await JsonLLM(client).complete(  # type: ignore[arg-type]
        model="gpt-4.1-mini", system="s", user="u", schema_name="classification", schema={}
    )
    assert data == {"a": 1}
    assert (call.stage, call.input_tokens, call.cached_tokens, call.output_tokens) == ("classification", 2000, 1500, 50)
    assert call.cost_usd == pytest.approx((500 * 0.40 + 1500 * 0.10 + 50 * 1.60) / 1_000_000)


async def test_json_llm_reads_deepseek_cache_field():
    usage = SimpleNamespace(prompt_tokens=100, completion_tokens=10, prompt_cache_hit_tokens=80)
    response = SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content="{}"))], usage=usage)

    async def create(**_):
        return response

    client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
    _, call = await JsonLLM(client, "json_object").complete(  # type: ignore[arg-type]
        model="deepseek-flash", system="s", user="u", schema_name="t", schema={}
    )
    assert call.cached_tokens == 80 and call.cost_usd is None


def test_summarize_groups_by_model_and_flags_unknown_prices():
    a = make_exchange().model_copy(update={"usage": (
        CallUsage(stage="classification", model="gpt-4.1-mini", input_tokens=100, output_tokens=10, cost_usd=0.001),
        CallUsage(stage="patient_reply", model="gpt-4.1", input_tokens=200, output_tokens=20, cost_usd=0.002),
    )})
    b = make_exchange().model_copy(update={"usage": (
        CallUsage(stage="verification", model="deepseek-flash", input_tokens=50, output_tokens=5),
    )})
    s = summarize([a, b])
    assert (s.turns, s.calls, s.input_tokens, s.output_tokens) == (2, 3, 350, 35)
    assert s.cost_usd == pytest.approx(0.003)
    assert s.cost_complete is False
    assert [m.model for m in s.by_model] == ["deepseek-flash", "gpt-4.1", "gpt-4.1-mini"]
    assert summarize([]).cost_complete is True


def test_usage_is_not_duplicated_in_stored_stage_results():
    from app.engine.types import Classification

    cls = Classification(topics=("open",), usage=CallUsage(stage="c", model="m"))
    assert "usage" not in cls.model_dump()


def test_usage_endpoint(client):
    s = client.post("/api/sessions", json={"case_id": "stable_angina_01", "persona_id": "downplayer"}).json()
    client.post(f"/api/branches/{s['branches'][0]['id']}/messages", json={"text": "Do you smoke?"})
    total = client.get("/api/dev/usage").json()
    assert total["turns"] >= 1 and total["calls"] == 0  # mock mode makes no LLM calls
    per_session = client.get("/api/dev/usage", params={"session_id": s["id"]}).json()
    assert per_session["turns"] == 1
    assert client.get("/api/dev/usage", params={"session_id": "nope"}).status_code == 404
