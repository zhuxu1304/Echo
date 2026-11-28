"""The patient's visible emotion and the walk-out rule, derived from trust/rapport.

One deterministic source for the avatar's face/gestures and the voice's tone:
`mood` is the lasting state (bands of trust and rapport), `reaction` is the
short response to what the student just said (signals of this turn).
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict

from app.engine.types import RelationshipUpdate

Mood = Literal["warm", "neutral", "uneasy", "guarded", "irritated", "hurt", "leaving"]
Reaction = Literal["pleased", "relieved", "confused", "annoyed", "offended", "puzzled"]

# The patient leaves when the mean of trust and rapport falls to this value or below.
WALKOUT_MEAN = 15

_TENSE_PERSONAS = frozenset({"anxious", "embarrassed"})  # get hurt/uneasy rather than angry
_OFFENSIVE = ("inappropriate", "unprofessional", "judgemental", "dismissive")
_ANNOYING = ("repeat", "leading", "stacked")
_CONFUSING = ("jargon",)


class Emotion(BaseModel):
    model_config = ConfigDict(frozen=True)

    mood: Mood
    reaction: Reaction | None = None
    intensity: float = 0.5  # 0..1, how strongly to show it


def walks_out(update: RelationshipUpdate | None) -> bool:
    """True if this turn pushed the relationship below the walk-out threshold.

    Only a turn that made things worse can end the consultation, so a low
    starting draw never ends a session before the student did anything wrong.
    """
    if update is None:
        return False
    worse = update.trust_after < update.trust_before or update.rapport_after < update.rapport_before
    return worse and update.trust_after + update.rapport_after <= 2 * WALKOUT_MEAN


def _mood(persona_id: str, trust: int, rapport: int) -> Mood:
    mean = (trust + rapport) / 2
    if mean <= 28:
        return "hurt" if persona_id in _TENSE_PERSONAS else "irritated"
    if trust < 40 or rapport < 35:
        return "uneasy" if persona_id in _TENSE_PERSONAS else "guarded"
    if trust > 65 and rapport > 60:
        return "warm"
    return "uneasy" if persona_id in _TENSE_PERSONAS and trust < 55 else "neutral"


def _reaction(update: RelationshipUpdate | None) -> Reaction | None:
    if update is None:
        return None
    signals = set(update.signals)
    if signals & set(_OFFENSIVE):
        return "offended"
    if signals & set(_CONFUSING):
        return "confused"
    if signals & set(_ANNOYING):
        return "annoyed"
    if "irrelevant" in signals:
        return "puzzled"
    gain = (update.trust_after - update.trust_before) + (update.rapport_after - update.rapport_before)
    if "empathy" in signals and gain > 0:
        return "relieved"
    if gain >= 6:
        return "pleased"
    return None


def patient_emotion(
    persona_id: str, trust: int, rapport: int,
    update: RelationshipUpdate | None = None, walked_out: bool = False,
) -> Emotion:
    reaction = _reaction(update)
    if walked_out:
        return Emotion(mood="leaving", reaction=reaction or "offended", intensity=1.0)
    mood = _mood(persona_id, trust, rapport)
    # Strong feelings at the extremes; a fresh reaction is always clearly visible.
    distance = abs((trust + rapport) / 2 - 50) / 50
    intensity = min(1.0, 0.45 + 0.55 * distance + (0.2 if reaction else 0.0))
    return Emotion(mood=mood, reaction=reaction, intensity=round(intensity, 2))


_MOOD_VOICE: dict[Mood, str] = {
    "warm": "relaxed and warm, audibly smiling, friendly and grateful, lively pitch",
    "neutral": "calm and matter-of-fact, polite",
    "uneasy": "nervous and hesitant: soft voice, small pauses, a slightly shaky, breathy delivery",
    "guarded": "cool and reserved: flat intonation, clipped phrasing, a little suspicious",
    "irritated": "clearly irritated and cold: tense, sharp, clipped words, exasperated breathing, "
                 "faster pace and harder consonants",
    "hurt": "hurt and close to tears: quiet, wavering voice, slow, with long pauses",
    "leaving": "fed up and upset: firm, cold and final, as if standing up to leave; "
               "emphatic stress on key words",
}

_REACTION_VOICE: dict[Reaction, str] = {
    "pleased": "Start with audible relief and warmth.",
    "relieved": "Sound touched and relieved, as if a weight was lifted.",
    "confused": "Sound confused by the doctor's wording, uncertain intonation.",
    "annoyed": "Let a short, impatient sigh-like breath come through before speaking.",
    "offended": "Sound clearly offended and indignant.",
    "puzzled": "Sound puzzled, as if the question made no sense.",
}


def voice_direction(emotion: Emotion) -> str:
    """Acting notes for text-to-speech; strong enough that the feeling is obvious."""
    strength = "very strongly and theatrically" if emotion.intensity >= 0.75 else "clearly and noticeably"
    parts = [f"Emotion: {_MOOD_VOICE[emotion.mood]}. Act this {strength}, like a stage actor."]
    if emotion.reaction:
        parts.append(_REACTION_VOICE[emotion.reaction])
    return " ".join(parts)
