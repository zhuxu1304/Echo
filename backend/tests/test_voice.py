from __future__ import annotations

import base64
import io
import wave
from types import SimpleNamespace

import pytest

from app.engine.ports import LLMError
from app.voice import OpenAIVoice


class FakeVoice:
    def __init__(self):
        self.calls = []

    async def transcribe(self, audio, filename, content_type):
        self.calls.append((audio, filename, content_type))
        return "How are you?"

    async def speak(self, text, persona, trust, rapport, sex, age, emotion=None):
        self.calls.append((text, persona.id, trust, rapport, sex, age))
        self.emotions = [*getattr(self, "emotions", []), emotion]
        return b"wav"


def test_transcription_is_separate_from_conversation_and_validates_upload(client):
    voice = FakeVoice()
    client.app.state.container.voice = voice
    session = client.post("/api/sessions", json={}).json()
    branch_id = session["branches"][0]["id"]
    response = client.post("/api/voice/transcriptions", content=b"audio", headers={"content-type": "audio/webm;codecs=opus"})
    assert response.json() == {"text": "How are you?"}
    assert voice.calls == [(b"audio", "recording.webm", "audio/webm")]
    assert client.get(f"/api/branches/{branch_id}").json()["exchanges"] == []
    assert client.post("/api/voice/transcriptions", content=b"x", headers={"content-type": "text/plain"}).status_code == 415
    assert client.post("/api/voice/transcriptions", content=b"", headers={"content-type": "audio/webm"}).status_code == 400


def test_speech_uses_saved_reply_and_original_turn_state(client):
    voice = FakeVoice()
    client.app.state.container.voice = voice
    session = client.post("/api/sessions", json={"case_id": "stable_angina_01", "persona_id": "downplayer", "initial_trust": 50, "initial_rapport": 50}).json()
    branch = session["branches"][0]["id"]
    first = client.post(f"/api/branches/{branch}/messages", json={"text": "Hello"}).json()
    client.post(f"/api/branches/{branch}/messages", json={"text": "I am sorry to hear that"})
    response = client.post(f"/api/voice/exchanges/{first['id']}/speech")
    assert response.status_code == 200
    assert response.content == b"wav"
    assert voice.calls[-1] == (first["patient_text"], "downplayer", 50, 50, "male", 58)


def test_voice_requires_openai_key(client):
    assert client.get("/api/voice/status").json() == {"available": False}
    assert client.post("/api/voice/transcriptions", content=b"audio", headers={"content-type": "audio/webm"}).status_code == 503


def test_unplayed_voice_response_does_not_disclose_and_blocks_followup(client):
    session = client.post("/api/sessions", json={"case_id": "stable_angina_01", "persona_id": "downplayer"}).json()
    branch = session["branches"][0]["id"]
    response = client.post(f"/api/branches/{branch}/messages", json={"text": "Do you smoke?", "await_playback": True})
    assert response.status_code == 201
    exchange = response.json()
    assert exchange["playback"] == "partial"
    assert exchange["debug"]["said"]
    assert client.get(f"/api/branches/{branch}/history").json()["confirmed_count"] == 0
    assert client.post(f"/api/branches/{branch}/messages", json={"text": "How many?"}).status_code == 409
    assert client.post(f"/api/sessions/{session['id']}/fork", json={"exchange_id": exchange["id"]}).status_code == 409

    completed = client.post(f"/api/voice/exchanges/{exchange['id']}/complete")
    assert completed.status_code == 200 and completed.json()["playback"] == "full"
    assert client.post(f"/api/voice/exchanges/{exchange['id']}/complete").json()["playback"] == "full"
    assert client.get(f"/api/branches/{branch}/history").json()["confirmed_count"] > 0
    assert client.post(f"/api/branches/{branch}/messages", json={"text": "How many?"}).status_code == 201


class FakeConnection:
    def __init__(self, transcript, pcm=b"\x00\x00"):
        self.transcript = transcript
        self.pcm = pcm
        self.sent = []

    async def __aenter__(self): return self
    async def __aexit__(self, *args): pass
    async def send(self, event): self.sent.append(event)
    def __aiter__(self): return self.events()

    async def events(self):
        yield SimpleNamespace(type="response.output_audio.delta", delta=base64.b64encode(self.pcm).decode())
        yield SimpleNamespace(type="response.output_audio_transcript.done", transcript=self.transcript)
        yield SimpleNamespace(type="response.done", response=SimpleNamespace(status="completed"))


@pytest.mark.asyncio
async def test_speech_rejects_changed_words_and_uses_state(downplayer):
    conn = FakeConnection("I have a fever")
    retry = FakeConnection("I have a fever")
    attempts = iter((conn, retry))
    client = SimpleNamespace(realtime=SimpleNamespace(connect=lambda **kwargs: next(attempts)))
    voice = OpenAIVoice(client, "gpt-transcribe", "gpt-realtime-2.1-mini")
    with pytest.raises(LLMError, match="did not match"):
        await voice.speak("I have no fever", downplayer, 30, 20, "male", 58)
    instructions = conn.sent[0]["session"]["instructions"]
    assert "guarded" in instructions and "cool and curt" in instructions
    assert conn.sent[1]["item"]["content"][0]["text"] == "I have no fever"
    assert retry.sent == conn.sent


def test_speech_endpoint_retries_mismatched_audio(client):
    session = client.post("/api/sessions", json={}).json()
    branch = session["branches"][0]["id"]
    exchange = client.post(f"/api/branches/{branch}/messages", json={"text": "Hello"}).json()
    first = FakeConnection("An unrelated transcript")
    retry = FakeConnection(exchange["patient_text"], pcm=b"\x01\x00")
    attempts = iter((first, retry))
    realtime = SimpleNamespace(connect=lambda **kwargs: next(attempts))
    client.app.state.container.voice = OpenAIVoice(
        SimpleNamespace(realtime=realtime), "gpt-transcribe", "gpt-realtime-2.1-mini",
    )

    response = client.post(f"/api/voice/exchanges/{exchange['id']}/speech")

    assert response.status_code == 200
    assert retry.sent == first.sent
    with wave.open(io.BytesIO(response.content), "rb") as wav:
        assert wav.readframes(wav.getnframes()) == b"\x01\x00"


@pytest.mark.asyncio
async def test_speech_accepts_matching_words_and_returns_wav(downplayer):
    conn = FakeConnection("Hello, doctor!")
    client = SimpleNamespace(realtime=SimpleNamespace(connect=lambda **kwargs: conn))
    voice = OpenAIVoice(client, "gpt-transcribe", "gpt-realtime-2.1-mini")
    audio = await voice.speak("Hello doctor.", downplayer, 70, 70, "female", 29)
    assert audio.startswith(b"RIFF")
    assert conn.sent[0]["session"]["audio"]["output"]["voice"] == "marin"
