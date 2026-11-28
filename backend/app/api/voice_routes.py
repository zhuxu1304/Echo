"""Recorded student input and speech for a previously stored patient answer."""

import logging
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field

from app.api.routes import AppContainer, get_container
from app.api import schemas
from app.engine.state import build_state

voice_router = APIRouter(prefix="/api/voice")
logger = logging.getLogger("uvicorn.error.moodpatient.voice")
MAX_AUDIO_BYTES = 10 * 1024 * 1024
_FORMATS = {
    "audio/webm": "recording.webm", "audio/ogg": "recording.ogg",
    "audio/mp4": "recording.mp4", "audio/wav": "recording.wav",
    "audio/mpeg": "recording.mp3",
}


class Transcript(BaseModel):
    text: str


class SpeechRequest(BaseModel):
    warmup_id: str | None = Field(default=None, max_length=64)


Milliseconds = Annotated[int, Field(strict=True, ge=0)]


class VoiceLatency(BaseModel):
    total_ms: Milliseconds
    recording_finalize_ms: Milliseconds
    transcription_ms: Milliseconds
    reply_ms: Milliseconds
    speech_request_ms: Milliseconds
    playback_start_ms: Milliseconds


def require_voice(c: AppContainer = Depends(get_container)) -> AppContainer:
    if c.voice is None:
        raise HTTPException(503, "Voice requires OPENAI_API_KEY on the server.")
    return c


@voice_router.get("/status")
def voice_status(c: AppContainer = Depends(get_container)) -> dict[str, bool]:
    return {"available": c.voice is not None}


@voice_router.post("/prewarm")
async def prewarm(c: AppContainer = Depends(require_voice)) -> dict[str, str | None]:
    assert c.voice is not None
    return {"warmup_id": c.voice.prewarm()}


@voice_router.post("/exchanges/{exchange_id}/latency", status_code=204)
def log_voice_latency(
    exchange_id: str, latency: VoiceLatency, c: AppContainer = Depends(get_container),
) -> Response:
    exchange = c.repo.get_exchange(exchange_id)
    logger.info(
        "voice_latency exchange_id=%s total_ms=%d recording_finalize_ms=%d transcription_ms=%d "
        "reply_ms=%d speech_request_ms=%d playback_start_ms=%d",
        exchange.id, latency.total_ms, latency.recording_finalize_ms, latency.transcription_ms,
        latency.reply_ms, latency.speech_request_ms, latency.playback_start_ms,
    )
    return Response(status_code=204)


@voice_router.post("/exchanges/{exchange_id}/complete", response_model=schemas.ExchangeView)
async def complete_playback(exchange_id: str, c: AppContainer = Depends(get_container)) -> schemas.ExchangeView:
    exchange = c.repo.get_exchange(exchange_id)
    async with c.lock_for(exchange.branch_id):
        exchange = c.repo.complete_playback(exchange_id)
    session = c.repo.get_session(exchange.session_id)
    return schemas.exchange_view(c.case(session.case_id), session.persona_id, exchange, exchange.depth + 1)


@voice_router.post("/transcriptions", response_model=Transcript)
async def transcribe(request: Request, c: AppContainer = Depends(require_voice)) -> Transcript:
    content_type = request.headers.get("content-type", "").split(";")[0].lower()
    if content_type not in _FORMATS:
        raise HTTPException(415, "Unsupported recording format.")
    audio = bytearray()
    async for chunk in request.stream():
        audio.extend(chunk)
        if len(audio) > MAX_AUDIO_BYTES:
            raise HTTPException(413, "Recording exceeds 10 MB.")
    if not audio:
        raise HTTPException(400, "Recording is empty.")
    assert c.voice is not None
    return Transcript(text=await c.voice.transcribe(bytes(audio), _FORMATS[content_type], content_type))


@voice_router.post("/exchanges/{exchange_id}/speech")
async def speech(
    exchange_id: str, body: SpeechRequest | None = None, c: AppContainer = Depends(require_voice),
) -> Response:
    exchange = c.repo.get_exchange(exchange_id)
    prepared = c.take_prepared_speech(exchange.id)
    if prepared is not None:
        audio = await prepared
        if audio is not None:
            logger.info("voice_parallel exchange_id=%s reused=true", exchange.id)
            return Response(audio, media_type="audio/wav", headers={"Cache-Control": "no-store"})
    session = c.repo.get_session(exchange.session_id)
    case = c.case(session.case_id)
    # Reconstruct this exchange's state, not the current branch head. Replays and
    # shared fork prefixes therefore always use the original turn's mood.
    state = build_state(c.repo.get_path(exchange.id), session.initial)
    assert c.voice is not None
    audio = await c.voice.speak(exchange.patient_text, case.persona(session.persona_id),
                                state.trust, state.rapport, case.patient.sex, case.patient.age,
                                emotion=schemas.exchange_emotion(session.persona_id, exchange),
                                warmup_id=body.warmup_id if body else None)
    return Response(audio, media_type="audio/wav", headers={"Cache-Control": "no-store"})
