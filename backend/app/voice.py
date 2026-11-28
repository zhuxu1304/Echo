"""OpenAI transcription and state-aware speech of an already accepted reply."""

from __future__ import annotations

import asyncio
import base64
import io
import re
import wave

from openai import APIError, AsyncOpenAI
from websockets.exceptions import WebSocketException

from app.case.models import Persona
from app.engine.emotion import Emotion, patient_emotion, voice_direction
from app.engine.ports import LLMError
from app.engine.relationship import rapport_band, trust_band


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
        emotion: Emotion | None = None,
    ) -> bytes:
        """Buffer and check the Realtime transcript before exposing any audio."""
        voice = "marin" if sex.lower() == "female" else "cedar"
        expected_words = _words(text)
        for _ in range(2):
            chunks: list[bytes] = []
            transcripts: list[str] = []
            completed = False
            try:
                async with asyncio.timeout(60):
                    async with self.client.realtime.connect(model=self.output_model, max_retries=0) as conn:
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
            except (APIError, TimeoutError, OSError, ValueError, WebSocketException) as exc:
                raise LLMError("Voice generation failed") from exc
            if completed and chunks and transcripts and _words(" ".join(transcripts)) == expected_words:
                break
        else:
            raise LLMError("Generated speech did not match the patient reply. Please retry.")
        output = io.BytesIO()
        with wave.open(output, "wb") as wav:
            wav.setnchannels(1)
            wav.setsampwidth(2)
            wav.setframerate(24000)
            wav.writeframes(b"".join(chunks))
        return output.getvalue()
