"""Recorded student input and speech for a previously stored patient answer."""

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel

from app.api.routes import AppContainer, get_container
from app.api import schemas
from app.engine.state import build_state

voice_router = APIRouter(prefix="/api/voice")
MAX_AUDIO_BYTES = 10 * 1024 * 1024
_FORMATS = {
    "audio/webm": "recording.webm", "audio/ogg": "recording.ogg",
    "audio/mp4": "recording.mp4", "audio/wav": "recording.wav",
    "audio/mpeg": "recording.mp3",
}


class Transcript(BaseModel):
    text: str


def require_voice(c: AppContainer = Depends(get_container)) -> AppContainer:
    if c.voice is None:
        raise HTTPException(503, "Voice requires OPENAI_API_KEY on the server.")
    return c


@voice_router.get("/status")
def voice_status(c: AppContainer = Depends(get_container)) -> dict[str, bool]:
    return {"available": c.voice is not None}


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
async def speech(exchange_id: str, c: AppContainer = Depends(require_voice)) -> Response:
    exchange = c.repo.get_exchange(exchange_id)
    session = c.repo.get_session(exchange.session_id)
    case = c.case(session.case_id)
    # Reconstruct this exchange's state, not the current branch head. Replays and
    # shared fork prefixes therefore always use the original turn's mood.
    state = build_state(c.repo.get_path(exchange.id), session.initial)
    assert c.voice is not None
    audio = await c.voice.speak(exchange.patient_text, case.persona(session.persona_id),
                                state.trust, state.rapport, case.patient.sex, case.patient.age,
                                emotion=schemas.exchange_emotion(session.persona_id, exchange))
    return Response(audio, media_type="audio/wav", headers={"Cache-Control": "no-store"})
