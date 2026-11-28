"""Settings from environment variables (and backend/.env)."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parent.parent
DEFAULT_ENV_FILE = BACKEND_DIR / ".env"
DEEPSEEK_BASE_URL = "https://api.deepseek.com"
DEEPSEEK_DEFAULT_MODEL = "deepseek-flash"

LLMMode = Literal["openai", "deepseek", "mock"]
StructuredOutput = Literal["json_schema", "json_object"]
_MODES: tuple[str, ...] = ("openai", "deepseek", "mock")


class ConfigError(Exception):
    pass


@dataclass(frozen=True)
class ProviderConfig:
    api_key: str | None
    base_url: str | None
    structured_output: StructuredOutput
    model_classifier: str
    model_generator: str
    model_verifier: str


@dataclass(frozen=True)
class Settings:
    llm_mode: LLMMode
    provider: ProviderConfig
    db_path: Path
    cases_dir: Path
    history_turns: int
    cors_origins: tuple[str, ...]
    persona_file: Path = BACKEND_DIR / "data" / "personas.yaml"
    dev_mode_allowed: bool = True  # enables /api/dev/* and draw overrides
    voice_api_key: str | None = None
    voice_base_url: str | None = None
    voice_transcription_model: str = "gpt-transcribe"
    voice_output_model: str = "gpt-realtime-2.1-mini"


def _int_env(name: str, default: int, low: int, high: int) -> int:
    raw = os.getenv(name)
    if raw is None:
        return default
    try:
        value = int(raw)
    except ValueError as exc:
        raise ConfigError(f"{name} must be an integer, got '{raw}'") from exc
    if not low <= value <= high:
        raise ConfigError(f"{name} must be between {low} and {high}")
    return value


def _bool_env(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    value = raw.strip().lower()
    if value in ("1", "true", "yes", "on"):
        return True
    if value in ("0", "false", "no", "off"):
        return False
    raise ConfigError(f"{name} must be true or false, got '{raw}'")


def _resolve_mode() -> LLMMode:
    explicit = os.getenv("LLM_MODE", "").strip().lower()
    if explicit:
        if explicit not in _MODES:
            raise ConfigError(f"LLM_MODE must be one of {', '.join(_MODES)}, got '{explicit}'")
        return explicit  # type: ignore[return-value]
    if os.getenv("OPENAI_API_KEY"):
        return "openai"
    if os.getenv("DEEPSEEK_API_KEY"):
        return "deepseek"
    return "mock"


def _provider(mode: LLMMode) -> ProviderConfig:
    if mode == "openai":
        key = os.getenv("OPENAI_API_KEY") or None
        if not key:
            raise ConfigError("LLM_MODE=openai requires OPENAI_API_KEY (set it in backend/.env)")
        return ProviderConfig(
            api_key=key,
            base_url=os.getenv("OPENAI_BASE_URL") or None,
            structured_output="json_schema",
            model_classifier=os.getenv("MODEL_CLASSIFIER", "gpt-4.1-mini"),
            model_generator=os.getenv("MODEL_GENERATOR", "gpt-4.1"),
            model_verifier=os.getenv("MODEL_VERIFIER", "gpt-4.1-mini"),
        )
    if mode == "deepseek":
        key = os.getenv("DEEPSEEK_API_KEY") or None
        if not key:
            raise ConfigError("LLM_MODE=deepseek requires DEEPSEEK_API_KEY (set it in backend/.env)")
        default = os.getenv("DEEPSEEK_MODEL", DEEPSEEK_DEFAULT_MODEL)
        return ProviderConfig(
            api_key=key,
            base_url=os.getenv("DEEPSEEK_BASE_URL", DEEPSEEK_BASE_URL),
            structured_output="json_object",  # DeepSeek chat API has no strict json_schema
            model_classifier=os.getenv("DEEPSEEK_MODEL_CLASSIFIER", default),
            model_generator=os.getenv("DEEPSEEK_MODEL_GENERATOR", default),
            model_verifier=os.getenv("DEEPSEEK_MODEL_VERIFIER", default),
        )
    return ProviderConfig(None, None, "json_schema", "mock", "mock", "mock")


def load_settings(env_file: Path | None = DEFAULT_ENV_FILE) -> Settings:
    if env_file is not None:
        load_dotenv(env_file)
    mode = _resolve_mode()
    origins = os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173")
    return Settings(
        llm_mode=mode,
        provider=_provider(mode),
        db_path=Path(os.getenv("DB_PATH", str(BACKEND_DIR / "var" / "moodpatient.db"))),
        cases_dir=Path(os.getenv("CASES_DIR", str(BACKEND_DIR / "data" / "cases"))),
        history_turns=_int_env("HISTORY_TURNS", 6, 1, 30),
        cors_origins=tuple(o.strip() for o in origins.split(",") if o.strip()),
        persona_file=Path(os.getenv("PERSONA_FILE", str(BACKEND_DIR / "data" / "personas.yaml"))),
        dev_mode_allowed=_bool_env("DEV_MODE_ALLOWED", True),
        voice_api_key=os.getenv("OPENAI_API_KEY") or None,
        voice_base_url=os.getenv("OPENAI_BASE_URL") or None,
        voice_transcription_model=os.getenv("VOICE_TRANSCRIPTION_MODEL", "gpt-transcribe"),
        voice_output_model=os.getenv("VOICE_OUTPUT_MODEL", "gpt-realtime-2.1-mini"),
    )
