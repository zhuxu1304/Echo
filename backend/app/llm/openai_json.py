"""Thin wrapper around OpenAI-compatible chat completions with JSON output.

Two output modes:
- json_schema: strict schema enforced by the provider (OpenAI)
- json_object: provider only guarantees valid JSON (DeepSeek); the schema is
  put into the system prompt and the callers validate the result.
"""

from __future__ import annotations

import json
from typing import Any

from openai import APIError, AsyncOpenAI

from app.config import StructuredOutput
from app.engine.ports import LLMError
from app.engine.types import CallUsage
from app.llm.pricing import estimate_cost

_REASONING_PREFIXES = ("o1", "o3", "o4", "gpt-5", "deepseek-reasoner")


def _supports_temperature(model: str) -> bool:
    return not model.startswith(_REASONING_PREFIXES)


def _usage(response: Any, model: str, stage: str) -> CallUsage:
    raw = getattr(response, "usage", None)
    prompt = int(getattr(raw, "prompt_tokens", 0) or 0)
    completion = int(getattr(raw, "completion_tokens", 0) or 0)
    details = getattr(raw, "prompt_tokens_details", None)
    cached = int(getattr(details, "cached_tokens", 0) or getattr(raw, "prompt_cache_hit_tokens", 0) or 0)
    return CallUsage(
        stage=stage,
        model=model,
        input_tokens=prompt,
        cached_tokens=cached,
        output_tokens=completion,
        cost_usd=estimate_cost(model, prompt, cached, completion),
    )


def _schema_instruction(schema: dict[str, Any]) -> str:
    return (
        "\n\nOUTPUT FORMAT: respond with a single json object and nothing else. "
        "It must match this JSON schema exactly (all keys required, no extra keys):\n"
        + json.dumps(schema, ensure_ascii=False)
    )


class JsonLLM:
    def __init__(self, client: AsyncOpenAI, structured_output: StructuredOutput = "json_schema") -> None:
        self._client = client
        self._mode = structured_output

    def _response_format(self, schema_name: str, schema: dict[str, Any]) -> dict[str, Any]:
        if self._mode == "json_object":
            return {"type": "json_object"}
        return {
            "type": "json_schema",
            "json_schema": {"name": schema_name, "schema": schema, "strict": True},
        }

    async def complete(
        self,
        *,
        model: str,
        system: str,
        user: str,
        schema_name: str,
        schema: dict[str, Any],
        temperature: float | None = None,
    ) -> tuple[dict[str, Any], CallUsage]:
        if self._mode == "json_object":
            system = system + _schema_instruction(schema)
        kwargs: dict[str, Any] = {
            "model": model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "response_format": self._response_format(schema_name, schema),
        }
        if temperature is not None and _supports_temperature(model):
            kwargs["temperature"] = temperature
        try:
            response = await self._client.chat.completions.create(**kwargs)
        except APIError as exc:
            raise LLMError(f"LLM call '{schema_name}' failed: {exc}") from exc
        content = response.choices[0].message.content if response.choices else None
        # DeepSeek replaces non-JSON output with spaces, so blank counts as empty.
        if not content or not content.strip():
            raise LLMError(f"LLM call '{schema_name}' returned no content")
        try:
            parsed = json.loads(content)
        except json.JSONDecodeError as exc:
            raise LLMError(f"LLM call '{schema_name}' returned invalid JSON") from exc
        if not isinstance(parsed, dict):
            raise LLMError(f"LLM call '{schema_name}' returned non-object JSON")
        return parsed, _usage(response, model, schema_name)


def string_array(enum: list[str] | None = None) -> dict[str, Any]:
    items: dict[str, Any] = {"type": "string"}
    if enum is not None:
        items["enum"] = enum
    return {"type": "array", "items": items}


def object_schema(properties: dict[str, Any]) -> dict[str, Any]:
    return {
        "type": "object",
        "properties": properties,
        "required": list(properties),
        "additionalProperties": False,
    }
