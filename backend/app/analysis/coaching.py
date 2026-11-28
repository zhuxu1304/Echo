"""Teaching content: why each communication behaviour matters and what to do instead.

Kept apart from the scoring arithmetic so tutors can edit the wording freely.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Advice:
    title: str  # what the student did (strength) or should work on (improvement)
    why: str  # why it matters for the patient / the history
    tip: str = ""  # what to do next time
    example: str = ""  # a concrete phrase the student could use


# Behaviours that earn credit.
STRENGTHS: dict[str, Advice] = {
    "introduction": Advice(
        "You introduced yourself",
        "Saying who you are and what you will do sets a safe frame and is the first step of building trust.",
    ),
    "empathy": Advice(
        "You acknowledged the patient's feelings",
        "Naming a worry or a hard situation makes patients feel heard; they then share more, "
        "including sensitive details.",
    ),
    "open_question": Advice(
        "You used open questions",
        "Open questions let the patient tell their story in their own words and often reveal "
        "information you would not have thought to ask about.",
    ),
    "summary": Advice(
        "You summarised and checked understanding",
        "A summary shows you listened, corrects misunderstandings early and invites the patient to add what is missing.",
    ),
    "explanation": Advice(
        "You explained why you were asking",
        "Explaining the purpose of a question makes personal or sensitive questions feel less intrusive.",
    ),
}

# Behaviours that cost trust, rapport or score.
PROBLEMS: dict[str, Advice] = {
    "inappropriate": Advice(
        "Avoid offensive or inappropriate remarks",
        "Insulting, sexual or harassing remarks destroy trust immediately and are a breach of professional conduct.",
        "Stay professional even when the conversation is difficult. If you made a mistake, apologise briefly and move on.",
        "I'm sorry, that came out wrong. Let's focus on what's been bothering you.",
    ),
    "unprofessional": Advice(
        "Keep professional boundaries",
        "Asking a patient for money, gifts or personal favours abuses their trust and makes them doubt "
        "that you are there to help them.",
        "Never ask a patient for anything for yourself. If you did, apologise and return to their concern.",
        "I'm sorry, I shouldn't have asked that. Let's get back to why you came in.",
    ),
    "dismissive": Advice(
        "Take the patient's concerns seriously",
        "Brushing off a worry ('it's nothing', 'calm down') makes patients stop talking and can hide important symptoms.",
        "Acknowledge the concern first, then explore it.",
        "I can see this is worrying you. Tell me more about what concerns you most.",
    ),
    "judgemental": Advice(
        "Ask without judging",
        "Blame ('you should have…', 'your own fault') makes patients defensive and less honest about habits and symptoms.",
        "Ask neutrally and normalise the topic before asking.",
        "Many people find it hard to come in sooner. What made it difficult?",
    ),
    "jargon": Advice(
        "Use everyday language",
        "Medical terms the patient does not know lead to wrong or vague answers, and they may be too embarrassed to ask.",
        "Translate technical terms into plain words, or explain them when you use them.",
        "Do you get out of breath? (instead of 'Do you have dyspnoea?')",
    ),
    "leading": Advice(
        "Avoid leading questions",
        "Questions that suggest an answer ('You don't smoke, do you?') push the patient to agree and bias the history.",
        "Ask neutrally and let the patient answer freely.",
        "Do you smoke, or have you ever smoked?",
    ),
    "stacked": Advice(
        "Ask one question at a time",
        "Several questions in one sentence usually get only the last one answered; the rest is lost.",
        "Split the questions and wait for each answer.",
        "When did it start? … (then) How often does it happen?",
    ),
    "repeat": Advice(
        "Keep track of what you have already heard",
        "Re-asking something the patient already answered suggests you were not listening and costs rapport.",
        "Build on the earlier answer instead, or summarise it and ask for more detail.",
        "You mentioned the tightness comes on when walking. How far can you walk before it starts?",
    ),
}

# Good practice that never happened in the conversation (missed opportunities).
MISSED: dict[str, Advice] = {
    "introduction": Advice(
        "Start by introducing yourself",
        "Patients want to know who they are talking to. An introduction is part of every structured consultation.",
        "Open with your name, your role and what the conversation is for.",
        "Hello, I'm Dr Lee, one of the doctors here. What brings you in today?",
    ),
    "open_question": Advice(
        "Begin with open questions",
        "Starting with closed questions turns the history into an interrogation and misses the patient's own story.",
        "Start broad and narrow down later (the 'cone' technique).",
        "What brings you in today? … Tell me more about that.",
    ),
    "empathy": Advice(
        "Show empathy at least once",
        "Patients hold back sensitive information until they feel understood. Empathy unlocks it.",
        "When the patient mentions a worry or a difficulty, name it before moving on.",
        "That sounds really exhausting. It's understandable you're worried.",
    ),
    "summary": Advice(
        "Summarise before you finish",
        "A closing summary checks that you understood correctly and gives the patient a chance to add what's missing.",
        "Recap the main points and ask whether anything is missing.",
        "So, for two months you've been very thirsty and tired. Have I got that right? Anything else?",
    ),
    "explanation": Advice(
        "Explain why you ask sensitive questions",
        "The patient held back on personal topics. Explaining the purpose makes such questions easier to answer.",
        "Before a personal question, give a one-sentence reason.",
        "I ask everyone this because it can affect the heart: do you smoke?",
    ),
}

# Order in which improvements are shown: the most serious first.
SEVERITY: tuple[str, ...] = (
    "inappropriate", "unprofessional", "dismissive", "judgemental",
    "missed:introduction", "missed:empathy", "missed:explanation",
    "jargon", "leading", "stacked", "repeat",
    "missed:open_question", "missed:summary",
)


def tip_for(signal: str) -> str:
    """Short next-time advice for a scored behaviour ('' for positive ones)."""
    advice = PROBLEMS.get(signal)
    return advice.tip if advice else ""
