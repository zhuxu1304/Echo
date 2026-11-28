"""Deterministic question-form detection (the LLM classifier was unreliable here).

Forms:
  open     explicit invitation to narrate: "Tell me...", "How would you describe...",
           "What's been going on?", "What worries you?", "Why do you think..."
  focused  wh-question asking for one specific value: "How long...", "How many...",
           "What is the tablet called?", "When did it start?"
  closed   yes/no question: "Do you...", "Are you...", "Any allergies?"
  none     no question at all
Only 'open' earns communication credit, and only when the context is appropriate
(decided in app.engine.relationship).
"""

from __future__ import annotations

import re
from typing import Literal

QuestionForm = Literal["open", "focused", "closed", "none"]

_OPEN = re.compile(
    r"^("
    r"tell me|describe|talk me through|walk me through|explain"
    r"|(can|could|would) you (tell|describe|talk|walk|explain)"
    r"|how (would|do|did|does|are|is|has|have|was|were) (you|it|things|that|this|your)"
    r"|what('s| is| has| was)? ?(been going on|going on|happening|happened|brings|brought|else"
    r"|worries|worried|concerns|matters|do you think|does it feel|did it feel|(is|was) it like)"
    r"|why"
    r")\b",
    re.IGNORECASE,
)
_WH_START = re.compile(r"^(how|what|when|where|which|who|whose|whom)\b", re.IGNORECASE)
_LEAD_IN = re.compile(
    r"^(so|and|okay|ok|right|alright|well|now|sorry|thanks|thank you|i see|i understand)[,.!]?\s+",
    re.IGNORECASE,
)
_SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+")

# Leading = presumes the answer: tag questions or presumptive phrasing.
_TAG_QUESTION = re.compile(
    r",\s*(don't|doesn't|didn't|isn't|aren't|wasn't|weren't|haven't|hasn't|won't|wouldn't|can't|"
    r"do|does|did|is|are|was|have|has|right)(\s+(you|it|they|he|she|there|i))?\s*\?\s*$",
    re.IGNORECASE,
)
_PRESUMPTIVE = re.compile(
    r"\b(i assume|i guess you|i take it|surely you|presumably you|you must have|i bet you)\b",
    re.IGNORECASE,
)


def _strip_lead_ins(sentence: str) -> str:
    previous = None
    text = sentence.strip()
    while previous != text:
        previous = text
        text = _LEAD_IN.sub("", text).strip()
    return text


def _sentences(utterance: str) -> list[str]:
    return [_strip_lead_ins(s) for s in _SENTENCE_SPLIT.split(utterance.strip()) if s.strip()]


def _sentence_form(sentence: str) -> QuestionForm:
    if _OPEN.match(sentence):
        return "open"
    if _WH_START.match(sentence):
        return "focused"
    if sentence.endswith("?"):
        return "closed"
    return "none"


def question_form(utterance: str) -> QuestionForm:
    """Most open form found in the utterance (open > focused > closed > none)."""
    forms = {_sentence_form(s) for s in _sentences(utterance)}
    for form in ("open", "focused", "closed"):
        if form in forms:
            return form  # type: ignore[return-value]
    return "none"


def is_open_question(utterance: str) -> bool:
    return question_form(utterance) == "open"


def is_leading(utterance: str) -> bool:
    return any(_TAG_QUESTION.search(s) or _PRESUMPTIVE.search(s) for s in _sentences(utterance))


# Everyday words a classifier sometimes mislabels as jargon.
_LAY_WORDS = frozenset({
    "doctor", "dr", "gp", "nurse", "pain", "ache", "symptom", "symptoms", "medication", "medicine",
    "tablet", "tablets", "pill", "pills", "blood pressure", "smoke", "smoking", "alcohol", "allergy",
    "allergies", "chest", "headache", "headaches", "diabetes", "heart attack", "operation", "surgery",
    # common lay names for conditions and symptoms
    "thrush", "infection", "infections", "migraine", "migraines", "cholesterol", "asthma", "stroke",
    "rash", "itch", "itching", "cough", "fever", "temperature", "nausea", "sick", "dizzy", "dizziness",
    "period", "periods", "urine", "wee", "sugar", "blood sugar", "heart", "breath", "breathless",
    "palpitations", "heartburn", "indigestion", "cigarettes", "contraception", "the pill", "vision",
})


def has_jargon(utterance: str, terms: tuple[str, ...]) -> bool:
    """Jargon counts only if a quoted term really occurs in the utterance and is not an everyday word."""
    text = utterance.lower()
    return any(
        t.strip() and t.strip().lower() not in _LAY_WORDS and t.strip().lower() in text for t in terms
    )


def is_stacked(utterance: str) -> bool:
    """Three or more separate questions in one turn."""
    return utterance.count("?") >= 3


_CONFIRMATION = re.compile(
    r"(have i got (that|it|this|everything) right|did i get (that|it|this) right|"
    r"is (that|this) (right|correct|accurate|about right)|does (that|this) sound (right|about right)|"
    r"am i right|is that it)\s*\?\s*$",
    re.IGNORECASE,
)


def is_confirmation_only(utterance: str) -> bool:
    """True if every question in the utterance only asks to confirm a recap (or there is none)."""
    questions = [s for s in _sentences(utterance) if s.endswith("?")]
    return all(_CONFIRMATION.search(q) for q in questions)
