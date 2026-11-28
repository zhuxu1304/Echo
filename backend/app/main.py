"""FastAPI application factory.

Run: uv run uvicorn app.main:create_app --factory --reload
"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from openai import AsyncOpenAI

from app.api.admin_case_routes import admin_case_router
from app.api.dev_routes import dev_router
from app.api.routes import AppContainer, router
from app.case.loader import load_cases, load_persona_library
from app.config import Settings, load_settings
from app.engine.pipeline import PipelineComponents, PipelineConfig
from app.engine.ports import LLMError
from app.llm.mock_components import KeywordClassifier, PassThroughVerifier, TemplateGenerator
from app.llm.openai_components import OpenAIClassifier, OpenAIGenerator, OpenAIVerifier
from app.llm.diagnosis_judge import OpenAIDiagnosisJudge, OverlapDiagnosisJudge
from app.analysis.semantic_diagnosis import DiagnosisJudge
from app.llm.openai_json import JsonLLM
from app.storage.repository import InvalidForkError, NotFoundError, Repository
from app.voice import OpenAIVoice
from app.api.voice_routes import voice_router
from app.api.history_routes import history_router

logger = logging.getLogger("moodpatient")


def build_components(settings: Settings) -> PipelineComponents:
    if settings.llm_mode == "mock":
        return PipelineComponents(KeywordClassifier(), TemplateGenerator(), PassThroughVerifier())
    p = settings.provider
    client = AsyncOpenAI(api_key=p.api_key, base_url=p.base_url, timeout=45.0, max_retries=1)
    llm = JsonLLM(client, p.structured_output)
    return PipelineComponents(
        classifier=OpenAIClassifier(llm, p.model_classifier),
        generator=OpenAIGenerator(llm, p.model_generator),
        verifier=OpenAIVerifier(llm, p.model_verifier),
    )


def build_judge(settings: Settings) -> DiagnosisJudge:
    """Semantic diagnosis grading uses the verifier model (a judging task)."""
    if settings.llm_mode == "mock":
        return OverlapDiagnosisJudge()
    p = settings.provider
    client = AsyncOpenAI(api_key=p.api_key, base_url=p.base_url, timeout=30.0, max_retries=1)
    return OpenAIDiagnosisJudge(JsonLLM(client, p.structured_output), p.model_verifier)


def _error(status: int, message: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"detail": message})


def create_app(
    settings: Settings | None = None, components: PipelineComponents | None = None
) -> FastAPI:
    settings = settings or load_settings()
    container = AppContainer(
        cases=load_cases(settings.cases_dir, settings.persona_file),
        repo=Repository(settings.db_path),
        components=components or build_components(settings),
        judge=build_judge(settings) if components is None else OverlapDiagnosisJudge(),
        config=PipelineConfig(history_turns=settings.history_turns),
        llm_mode=settings.llm_mode if components is None else "custom",
        dev_mode_allowed=settings.dev_mode_allowed,
        persona_library=load_persona_library(settings.persona_file),
        cases_dir=settings.cases_dir,
        voice=OpenAIVoice(
            AsyncOpenAI(api_key=settings.voice_api_key, base_url=settings.voice_base_url, timeout=45.0, max_retries=1),
            settings.voice_transcription_model,
            settings.voice_output_model,
        ) if settings.voice_api_key else None,
    )
    @asynccontextmanager
    async def lifespan(_: FastAPI):
        try:
            yield
        finally:
            await container.close_prepared_speech()
            if container.voice is not None:
                await container.voice.close()

    app = FastAPI(title="MoodPatient API", version="0.1.0", lifespan=lifespan)
    app.state.container = container
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.cors_origins),
        allow_methods=["GET", "POST", "DELETE"],
        allow_headers=["Content-Type"],
    )

    @app.exception_handler(NotFoundError)
    async def _not_found(_: Request, exc: NotFoundError) -> JSONResponse:
        return _error(404, str(exc))

    @app.exception_handler(InvalidForkError)
    async def _conflict(_: Request, exc: InvalidForkError) -> JSONResponse:
        return _error(409, str(exc))

    @app.exception_handler(LLMError)
    async def _llm(_: Request, exc: LLMError) -> JSONResponse:
        logger.error("LLM failure: %s", exc)
        return _error(502, "The language model is unavailable right now. Please try again.")

    app.include_router(router)
    app.include_router(dev_router)
    app.include_router(admin_case_router)
    app.include_router(voice_router)
    app.include_router(history_router)
    p = settings.provider
    logger.info(
        "MoodPatient started in %s mode (classifier=%s, generator=%s, verifier=%s)",
        container.llm_mode, p.model_classifier, p.model_generator, p.model_verifier,
    )
    return app
