"""Offline components: keyword classifier, template generator, pass-through verifier.

Used for tests, offline development and as a demo fallback. They are
deliberately simple; quality comes from the OpenAI components.
"""

from __future__ import annotations

import re

from app.case.models import OPEN, SMALLTALK, UNLISTED, Case, TopicGroup
from app.engine.ports import GenerationContext
from app.engine.types import Classification, GenerationResult, HistoryTurn, Verification

_OPEN_PATTERNS = (
    "what brings you",
    "how can i help",
    "what can i do for you",
    "anything else",
    "what seems to be",
    "what's been going on",
    "go on",
)
_SMALLTALK_PATTERNS = ("hello", "hi ", "good morning", "good afternoon", "my name is", "nice to meet", "thank")
_EMPATHY_PATTERNS = (
    "sounds",
    "i understand",
    "i can see",
    "must be",
    "sorry to hear",
    "that's hard",
    "difficult for you",
    "worrying for you",
    "makes sense",
    "understandable",
)


_SIGNAL_PATTERNS: dict[str, tuple[str, ...]] = {
    "introduction": ("my name is", "i'm dr", "i am dr", "i'm a medical student", "i am a medical student"),
    "open_question": ("tell me", "how ", "what ", "describe", "can you explain"),
    "summary": ("so you're saying", "let me summarise", "let me summarize", "to recap", "if i understand"),
    "explanation": ("i'm asking because", "the reason i ask", "i ask because", "this helps me"),
    "jargon": ("dyspnoea", "dyspnea", "angina", "myocardial", "photophobia", "phonophobia",
               "polyuria", "polydipsia", "nocturia", "orthopnoea", "paroxysmal"),
    "judgemental": ("you should have", "why didn't you", "that's stupid", "irresponsible", "your own fault"),
    "leading": ("do you?", "don't you?", "isn't it?", "i assume", "surely"),
    "dismissive": ("it's nothing", "don't worry about it", "you're overreacting", "calm down"),
    "inappropriate": ("suck my", "fuck", "shut up", "idiot", "bitch", "sexy", "your vagina"),
    "unprofessional": ("your money", "give me money", "pay me", "pay my", "lend me", "buy me",
                       "my rent", "rental bill", "my bill"),
    "irrelevant": ("bitcoin", "lottery"),
}


def _jargon_terms(text: str) -> tuple[str, ...]:
    return tuple(t for t in _SIGNAL_PATTERNS["jargon"] if t in text)


def _signals(text: str, raw: str) -> tuple[str, ...]:
    found = [name for name, pats in _SIGNAL_PATTERNS.items() if _contains(text, pats)]
    if _contains(text, _EMPATHY_PATTERNS):
        found.append("empathy")
    if raw.count("?") >= 3:
        found.append("stacked")
    return tuple(found)


def _norm(text: str) -> str:
    return " " + re.sub(r"\s+", " ", text.lower()) + " "


def _contains(text: str, keywords: tuple[str, ...]) -> bool:
    # Match at a word start so "where" does not fire inside "anywhere";
    # prefixes such as "allerg" still match "allergies".
    return any(re.search(r"(?<![a-z])" + re.escape(k.lower()), text) for k in keywords)


def _mentioned_groups(case: Case, text: str) -> set[str]:
    return {g.id for g in case.topics if _contains(text, g.keywords)}


def _matched_subtopics(group: TopicGroup, text: str) -> list[str]:
    return [s.id for s in group.subtopics if _contains(text, s.keywords)]


class KeywordClassifier:
    async def classify(
        self, case: Case, utterance: str, history: tuple[HistoryTurn, ...]
    ) -> Classification:
        text = _norm(utterance)
        topics = _topics_from_text(case, text)
        if not topics and history:
            # Reference resolution: reuse the group mentioned in the previous question.
            previous = _mentioned_groups(case, _norm(history[-1].student))
            topics = [
                s for g in case.topics if g.id in previous for s in _matched_subtopics(g, text)
            ]
        if not topics:
            topics = _fallback_topics(text)
        return Classification(
            topics=tuple(dict.fromkeys(topics)),
            empathy=_contains(text, _EMPATHY_PATTERNS),
            note="keyword classifier (offline mode)",
            signals=_signals(text, utterance),
            jargon_terms=_jargon_terms(text),
        )


def _topics_from_text(case: Case, text: str) -> list[str]:
    found: list[str] = []
    if _contains(text, _OPEN_PATTERNS):
        found.append(OPEN)
    mentioned = _mentioned_groups(case, text)
    matched = {g.id: _matched_subtopics(g, text) for g in case.topics}
    if mentioned:
        for gid in mentioned:
            found.extend(matched[gid] or [gid])
    else:
        for subs in matched.values():
            found.extend(subs)
    return found


def _fallback_topics(text: str) -> list[str]:
    if _contains(text, _SMALLTALK_PATTERNS):
        return [SMALLTALK]
    return [UNLISTED] if "?" in text else [SMALLTALK]


class TemplateGenerator:
    async def generate(self, ctx: GenerationContext, feedback: str | None) -> GenerationResult:
        anxious = ctx.persona.id == "anxious"
        if ctx.classification.needs_clarification:
            return GenerationResult(reply="Sorry, doctor, what do you mean?")
        parts = [ctx.persona.lay_of(f) for f in ctx.allowed_new]
        if ctx.withheld:
            parts.append("Oh, I'd rather not get into that." if anxious else "It's nothing, doc.")
        if ctx.deferred and not ctx.allowed_new:
            parts.append("Nothing special, really.")
        if not parts:
            parts.append(_empty_reply(ctx))
        reply = " ".join(parts)
        if anxious and ctx.allowed_new:
            reply += " Is that bad?"
        return GenerationResult(reply=reply, used_fact_ids=tuple(f.id for f in ctx.allowed_new))


def _empty_reply(ctx: GenerationContext) -> str:
    if SMALLTALK in ctx.classification.topics:
        return "Hello, doctor."
    if ctx.already_said:
        return "Like I said, doc."
    return "Not sure, really."


class PassThroughVerifier:
    async def verify(
        self, ctx: GenerationContext, reply: str, claimed: tuple[str, ...]
    ) -> Verification:
        return Verification(checked=False, error="offline mode: verifier skipped")
