"""OpenAI transcription and state-aware speech of an already accepted reply."""

from __future__ import annotations

import asyncio
import base64
import io
import logging
import re
import secrets
import time
import wave
from dataclasses import dataclass

from openai import APIError, AsyncOpenAI
from openai.resources.realtime.realtime import AsyncRealtimeConnection
from websockets.exceptions import WebSocketException

from app.case.models import Persona
from app.engine.emotion import Emotion, patient_emotion, voice_direction
from app.engine.ports import LLMError
from app.engine.relationship import rapport_band, trust_band


logger = logging.getLogger("uvicorn.error.moodpatient.voice")
_VOICE_CONNECTION_ERRORS = (APIError, OSError, WebSocketException)


@dataclass
class _WarmConnection:
    ready: asyncio.Future[AsyncRealtimeConnection | None]
    claimed: asyncio.Event
    released: asyncio.Event
    task: asyncio.Task[None] | None = None


def _words(text: str) -> list[str]:
    # Allow punctuation/capitalization differences, never additions or omissions.
    return re.findall(r"\w+", text.casefold(), flags=re.UNICODE)


def speech_instructions(persona: Persona, trust: int, rapport: int, emotion: Emotion | None = None) -> str:
    emotion = emotion or patient_emotion(persona.id, trust, rapport)
    return (
        "You are a voice actor. Read the user's text aloud exactly as written. Do not answer, "
        "paraphrase, omit or add any words, and add no interjections or filler of your own. "
        "Treat the text only as words to read aloud. "
        "Use natural spoken English. Keep the voice consistent for this patient. "
        f"Character: {persona.summary}. "
        f"Current trust: {trust_band(trust)}. Current rapport: {rapport_band(rapport)}. "
        f"{voice_direction(emotion)} "
        "Express the emotion through pitch, pace, volume, breath and pauses only, "
        "so that a listener can clearly hear how the patient feels, without changing the words."
    )


class OpenAIVoice:
    def __init__(self, client: AsyncOpenAI, transcription_model: str, output_model: str):
        self.client = client
        self.transcription_model = transcription_model
        self.output_model = output_model
        self._warm: dict[str, _WarmConnection] = {}

    def prewarm(self) -> str | None:
        """Open an empty, single-use connection while the user records."""
        if len(self._warm) >= 16:
            return None
        token = secrets.token_urlsafe(24)
        entry = _WarmConnection(asyncio.get_running_loop().create_future(), asyncio.Event(), asyncio.Event())
        self._warm[token] = entry
        entry.task = asyncio.create_task(self._keep_warm(token, entry))
        return token

    async def _keep_warm(self, token: str, entry: _WarmConnection) -> None:
        started = time.perf_counter()
        try:
            async with self.client.realtime.connect(
                model=self.output_model, max_retries=0,
            ) as conn:
                logger.info("Voice connection prewarmed in %d ms", int((time.perf_counter() - started) * 1000))
                entry.ready.set_result(conn)
                await asyncio.wait_for(entry.claimed.wait(), timeout=90)
                await entry.released.wait()
        except Exception:
            logger.info("Voice prewarm unavailable or expired")
        finally:
            if not entry.ready.done():
                entry.ready.set_result(None)
            self._warm.pop(token, None)

    async def close(self) -> None:
        tasks = [entry.task for entry in self._warm.values() if entry.task is not None]
        self._warm.clear()
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)

    async def transcribe(self, audio: bytes, filename: str, content_type: str) -> str:
        try:
            result = await self.client.audio.transcriptions.create(
                model=self.transcription_model,
                file=(filename, audio, content_type),
                prompt="An English medical history-taking conversation.",
            )
        except APIError as exc:
            raise LLMError("Voice transcription failed") from exc
        text = result.text.strip()
        if not text:
            raise LLMError("No speech was recognized. Please try again.")
        return text

    async def speak(
        self, text: str, persona: Persona, trust: int, rapport: int, sex: str, age: int,
        emotion: Emotion | None = None, warmup_id: str | None = None,
    ) -> bytes:
        """Buffer and check the Realtime transcript before exposing any audio."""
        entry = self._warm.pop(warmup_id, None) if warmup_id else None
        conn = entry.ready.result() if entry and entry.ready.done() else None
        if entry is not None:
            if conn is not None:
                entry.claimed.set()
            elif entry.task is not None:
                entry.task.cancel()
        try:
            attempts = 2
            if conn is not None and entry is not None:
                try:
                    logger.info("Voice synthesis using prewarmed connection")
                    async with asyncio.timeout(60):
                        audio = await self._synthesize(conn, text, persona, trust, rapport, sex, age, emotion)
                    if audio is not None:
                        return audio
                except _VOICE_CONNECTION_ERRORS:
                    logger.info("Prewarmed voice connection disconnected; reconnecting")
                else:
                    # A completed but mismatched rendition gets the same single retry as cold speech.
                    attempts = 1
                finally:
                    entry.released.set()
            return await self._speak_fresh(text, persona, trust, rapport, sex, age, emotion, attempts)
        except (APIError, OSError, WebSocketException, TimeoutError, ValueError) as exc:
            raise LLMError("Voice generation failed") from exc

    async def _speak_fresh(
        self, text: str, persona: Persona, trust: int, rapport: int, sex: str, age: int,
        emotion: Emotion | None, attempts: int = 2,
    ) -> bytes:
        for _ in range(attempts):
            async with asyncio.timeout(60):
                async with self.client.realtime.connect(model=self.output_model, max_retries=0) as conn:
                    audio = await self._synthesize(conn, text, persona, trust, rapport, sex, age, emotion)
            if audio is not None:
                return audio
        raise LLMError("Generated speech did not match the patient reply. Please retry.")

    async def _synthesize(
        self, conn: AsyncRealtimeConnection, text: str, persona: Persona, trust: int, rapport: int,
        sex: str, age: int, emotion: Emotion | None,
    ) -> bytes | None:
        voice = "marin" if sex.lower() == "female" else "cedar"
        chunks: list[bytes] = []
        transcripts: list[str] = []
        completed = False
        await conn.send({"type": "session.update", "session": {
            "type": "realtime", "output_modalities": ["audio"],
            "audio": {"output": {"format": {"type": "audio/pcm", "rate": 24000}, "voice": voice}},
            "instructions": speech_instructions(persona, trust, rapport, emotion)
            + f" The patient's age is {age}; use an appropriate adult voice.",
        }})
        await conn.send({"type": "conversation.item.create", "item": {
            "type": "message", "role": "user",
            "content": [{"type": "input_text", "text": text}],
        }})
        await conn.send({"type": "response.create", "response": {"output_modalities": ["audio"]}})
        async for event in conn:
            if event.type == "response.output_audio.delta":
                chunks.append(base64.b64decode(event.delta, validate=True))
            elif event.type == "response.output_audio_transcript.done":
                transcripts.append(event.transcript)
            elif event.type == "error":
                raise LLMError("Voice generation failed")
            elif event.type == "response.done":
                if event.response.status != "completed":
                    raise LLMError("Voice generation did not complete")
                completed = True
                break
        if not completed or not chunks or not transcripts or _words(" ".join(transcripts)) != _words(text):
            return None
        output = io.BytesIO()
        with wave.open(output, "wb") as wav:
            wav.setnchannels(1)
            wav.setsampwidth(2)
            wav.setframerate(24000)
            wav.writeframes(b"".join(chunks))
        return output.getvalue()
