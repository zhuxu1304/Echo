"""Smoke-test the configured LLM provider: list models, run one patient turn.

Usage (from backend/):  uv run python -m app.check_llm
Costs a handful of tokens. Prints model ids and the outcome, never the API key.
"""

from __future__ import annotations

import asyncio
import sys

from openai import APIError, AsyncOpenAI

from app.case.loader import load_cases
from app.config import ConfigError, load_settings
from app.engine.pipeline import PipelineConfig, run_turn
from app.engine.ports import LLMError
from app.main import build_components


async def _list_models(client: AsyncOpenAI) -> list[str]:
    page = await client.models.list()
    return sorted(m.id for m in page.data)


async def main() -> int:
    try:
        settings = load_settings()
    except ConfigError as exc:
        print(f"Config error: {exc}")
        return 2
    p = settings.provider
    print(f"Mode: {settings.llm_mode}  base_url: {p.base_url or 'default'}  output: {p.structured_output}")
    print(f"Models: classifier={p.model_classifier} generator={p.model_generator} verifier={p.model_verifier}")
    if settings.llm_mode == "mock":
        print("Mock mode: nothing to check. Set DEEPSEEK_API_KEY or OPENAI_API_KEY in backend/.env.")
        return 0

    client = AsyncOpenAI(api_key=p.api_key, base_url=p.base_url, timeout=45.0)
    try:
        available = await _list_models(client)
        print(f"Available models: {', '.join(available) or '(none listed)'}")
        missing = {p.model_classifier, p.model_generator, p.model_verifier} - set(available)
        if available and missing:
            print(f"WARNING: configured model(s) not listed by the provider: {', '.join(sorted(missing))}")
    except APIError as exc:
        print(f"Could not list models: {exc}")

    case = load_cases(settings.cases_dir, settings.persona_file)["stable_angina_01"]
    persona = case.persona("downplayer")
    try:
        outcome = await run_turn(
            case, persona, (), "Do you smoke?", build_components(settings), PipelineConfig()
        )
    except LLMError as exc:
        print(f"Turn failed: {exc}")
        return 1
    print(f"Topics: {outcome.classification.topics}")
    print(f"Allowed: {outcome.disclosure.allowed_new}  Said: {outcome.said_fact_ids}")
    print(f"Patient: {outcome.patient_text}")
    print(f"Fallback used: {outcome.fallback_used}  Timings (ms): {outcome.timings_ms}")
    total = 0.0
    for u in outcome.usage:
        cost = "unknown price" if u.cost_usd is None else f"${u.cost_usd:.5f}"
        total += u.cost_usd or 0.0
        print(f"  usage {u.stage:<15} {u.model:<16} in={u.input_tokens} (cached {u.cached_tokens}) out={u.output_tokens} {cost}")
    print(f"  estimated turn cost: ${total:.5f} (list-price estimate, verify on the provider's pricing page)")
    for i, a in enumerate(outcome.attempts, 1):
        v = a.verification
        print(f"  attempt {i}: accepted={a.accepted} verified={v.checked} "
              f"leaks={list(a.illegal_fact_ids) + list(v.leaked_fact_ids)} "
              f"contradictions={list(v.contradictions)} fabrications={list(v.fabrications)} {v.error}")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
