"""Patient emotion (avatar + voice) and the walk-out game-over rule."""

from __future__ import annotations

from app.engine.emotion import WALKOUT_MEAN, Emotion, patient_emotion, voice_direction, walks_out
from app.engine.types import RelationshipUpdate
from app.voice import speech_instructions


def _update(before: tuple[int, int], after: tuple[int, int], signals: tuple[str, ...] = ()) -> RelationshipUpdate:
    return RelationshipUpdate(signals=signals, trust_before=before[0], rapport_before=before[1],
                              trust_after=after[0], rapport_after=after[1])


def test_walks_out_only_when_a_bad_turn_crosses_the_threshold():
    low = 2 * WALKOUT_MEAN
    assert walks_out(_update((30, 30), (15, 15), ("inappropriate",)))
    assert not walks_out(_update((30, 30), (16, 15)))  # mean just above the threshold
    # A low starting draw does not end the session if the turn did not make it worse.
    assert not walks_out(_update((10, 10), (10, 10)))
    assert not walks_out(_update((5, 5), (8, 9), ("empathy",)))
    assert not walks_out(None)
    assert low == 30


def test_mood_follows_trust_and_rapport_bands():
    assert patient_emotion("downplayer", 80, 75).mood == "warm"
    assert patient_emotion("downplayer", 50, 50).mood == "neutral"
    assert patient_emotion("downplayer", 35, 50).mood == "guarded"
    assert patient_emotion("anxious", 35, 50).mood == "uneasy"
    assert patient_emotion("skeptic", 20, 25).mood == "irritated"
    assert patient_emotion("embarrassed", 20, 25).mood == "hurt"


def test_reaction_reflects_this_turn():
    rude = patient_emotion("downplayer", 40, 40, _update((55, 55), (40, 40), ("inappropriate",)))
    assert rude.reaction == "offended"
    jargon = patient_emotion("downplayer", 50, 50, _update((54, 53), (50, 50), ("jargon",)))
    assert jargon.reaction == "confused"
    kind = patient_emotion("downplayer", 60, 60, _update((52, 55), (60, 60), ("empathy",)))
    assert kind.reaction == "relieved"
    assert patient_emotion("downplayer", 50, 50, _update((50, 50), (50, 50))).reaction is None


def test_extremes_and_reactions_are_shown_more_strongly():
    calm = patient_emotion("downplayer", 50, 50)
    extreme = patient_emotion("downplayer", 10, 20)
    assert extreme.intensity > calm.intensity
    leaving = patient_emotion("downplayer", 10, 10, _update((30, 30), (10, 10), ("judgemental",)), walked_out=True)
    assert leaving == Emotion(mood="leaving", reaction="offended", intensity=1.0)


def test_voice_direction_is_explicit_and_keeps_words(downplayer):
    text = voice_direction(Emotion(mood="irritated", reaction="annoyed", intensity=0.9))
    assert "irritated" in text and "theatrically" in text and "sigh" in text
    instructions = speech_instructions(downplayer, 20, 20, Emotion(mood="irritated", intensity=0.9))
    assert "exactly as written" in instructions and "irritated" in instructions
    # Without an explicit emotion the bands still decide the tone.
    assert "warm" in speech_instructions(downplayer, 80, 80)


def _session(client, trust: int, rapport: int) -> tuple[str, str]:
    session = client.post("/api/sessions", json={
        "case_id": "stable_angina_01", "persona_id": "downplayer",
        "initial_trust": trust, "initial_rapport": rapport,
    }).json()
    return session["id"], session["branches"][0]["id"]


def test_patient_walks_out_and_branch_is_closed(client):
    session_id, branch = _session(client, 20, 20)
    first = client.post(f"/api/branches/{branch}/messages", json={"text": "Hello, what brings you in?"}).json()
    assert first["walked_out"] is False
    assert set(first["emotion"]) == {"mood", "reaction", "intensity"}
    last = client.post(f"/api/branches/{branch}/messages", json={"text": "Shut up, you idiot"}).json()
    assert last["walked_out"] is True
    assert last["emotion"]["mood"] == "leaving"
    assert last["patient_text"] == "Right. I think I've had enough of this, doc. I'll see myself out."
    assert last["debug"]["said"] == [] and last["debug"]["attempts"] == []
    # The branch is over: no more questions, and no retry from the walk-out turn itself.
    assert client.post(f"/api/branches/{branch}/messages", json={"text": "Sorry"}).status_code == 409
    assert client.post(f"/api/sessions/{session_id}/fork", json={"exchange_id": last["id"]}).status_code == 409
    # Retrying from the turn before is allowed.
    assert client.post(f"/api/sessions/{session_id}/fork", json={"exchange_id": first["id"]}).status_code == 201
