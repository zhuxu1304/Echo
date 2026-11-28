"""Deterministic question-form detection.

Whether a question is open is grammatical, so the program decides it instead
of the LLM classifier (which tended to label yes/no questions as open).
Open: invites a narrative ("How...", "What...", "Why...", "Tell me...",
"Describe...", "Can you tell me..."). Closed: yes/no ("Do you...", "Are you...").
"""

from __future__ import annotations

import re

_OPEN_START = re.compile(
    r"^(how|what|why|tell me|describe|talk me through|walk me through|"
    r"(can|could|would) you (tell|describe|talk|walk|explain)|explain)\b",
    re.IGNORECASE,
)
# Phrases before the real question that do not change its form.
_LEAD_IN = re.compile(
    r"^(so|and|okay|ok|right|alright|well|now|sorry|thanks|thank you|i see|i understand)[,.!]?\s+",
    re.IGNORECASE,
)
_SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+")


def _strip_lead_ins(sentence: str) -> str:
    previous = None
    text = sentence.strip()
    while previous != text:
        previous = text
        text = _LEAD_IN.sub("", text).strip()
    return text


def is_open_question(utterance: str) -> bool:
    """True if any sentence of the utterance is an open question or open invitation."""
    sentences = [s for s in _SENTENCE_SPLIT.split(utterance.strip()) if s]
    return any(_OPEN_START.match(_strip_lead_ins(s)) for s in sentences)
