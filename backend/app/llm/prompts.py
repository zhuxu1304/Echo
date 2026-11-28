"""Prompt builders for classifier, generator and verifier."""

from __future__ import annotations

from collections.abc import Iterable

from app.case.models import OPEN, SMALLTALK, UNLISTED, Case, Fact, Persona
from app.engine.ports import GenerationContext
from app.engine.relationship import rapport_band, trust_band
from app.engine.types import HistoryTurn

# --------------------------------------------------------------------------
# shared helpers
# --------------------------------------------------------------------------


def format_history(history: tuple[HistoryTurn, ...]) -> str:
    if not history:
        return "(conversation just started)"
    lines: list[str] = []
    for turn in history:
        lines.append(f"Student: {turn.student}")
        lines.append(f"Patient: {turn.patient}")
    return "\n".join(lines)


def _fact_lines(
    facts: Iterable[Fact], persona: Persona, reasons: dict[str, str] | None = None
) -> str:
    rows = []
    for f in facts:
        reason = f"  [why allowed: {reasons[f.id]}]" if reasons and f.id in reasons else ""
        rows.append(f'- {f.id}: {f.statement} (how you say it: "{persona.lay_of(f)}"){reason}')
    return "\n".join(rows) if rows else "(none)"


def _topic_labels(case: Case, facts: Iterable[Fact]) -> str:
    labels = dict.fromkeys(case.topic_label(f.topic) for f in facts)
    return "\n".join(f"- {label}" for label in labels) or "(none)"


# --------------------------------------------------------------------------
# classifier
# --------------------------------------------------------------------------

CLASSIFIER_SYSTEM = f"""You analyse one utterance of a medical student who is taking a history from a patient.
Map the utterance to topics from the catalogue. Rules:
- List EVERY topic the utterance asks about; compound questions give several topics.
- Use a SUBTOPIC id (e.g. "smoking.amount") when the question targets that specific aspect.
- Use a GROUP id (e.g. "smoking") when the question is broad about the area ("Tell me about your smoking", "Any medical problems?", "Are you taking any medication?", "Any illnesses in the family?"). Use a SUBTOPIC only when the question names that specific aspect ("anything for your blood pressure?", "what is the tablet called?", "how many a day?").
- Closed or leading questions map to the same topic ("You don't smoke, do you?" -> smoking.status).
- Resolve references with the recent conversation ("How long has that been going on?" after talking about smoking -> smoking.duration; after talking about the chest pain -> pain.onset).
- "{OPEN}": open invitations to talk with no specific target ("What brings you in today?", "How can I help?", "Anything else?", "Go on").
- "{SMALLTALK}": greetings, introductions, thanks, explanations, consent, small talk without a clinical question.
- "{UNLISTED}": clinical questions not covered by any catalogue topic.
- empathy = true only if the student makes a STATEMENT acknowledging or validating the patient's feelings or situation ("That sounds worrying", "I can see this is hard with your job", "It's completely normal to feel awkward about this"). Merely asking about feelings ("Are you worried?") is not empathy. Politeness alone ("thanks", "okay") is not empathy.
- needs_clarification = true only if the referent is genuinely ambiguous, so a real patient would ask what is meant. Then include only the topics you are confident about.
- signals: every communication behaviour present in the utterance, from this list:
  introduction (student states their name or role), empathy (as defined above),
  summary (summarises or checks understanding of what the patient said),
  explanation (explains why they ask or what happens next),
  jargon (medical terms a layperson would not understand, e.g. "dyspnoea", "angina", "photophobia", "polyuria"),
  judgemental (blames, moralises or criticises the patient),
  dismissive (brushes off or belittles the patient's concern),
  inappropriate (sexual remarks, insults, profanity aimed at the patient, harassment, threats, demeaning language, or intrusive sexual/anatomical questions with no clinical purpose, e.g. asking a male patient whether he has a vagina),
  unprofessional (the student crosses a professional boundary for their own benefit: asking the patient for money, to pay the student's bills or rent, for loans, gifts, personal favours, or trying to sell them something),
  irrelevant (off-topic or absurd remarks unrelated to the consultation, e.g. asking about bitcoin or the lottery; requests for money or favours are unprofessional, NOT irrelevant; normal greetings and polite small talk are NOT irrelevant; a clinical question that is merely missing from the catalogue is NOT irrelevant).
- jargon_terms: the exact technical medical terms from the utterance that a layperson would not understand (empty if none). Everyday words such as doctor, GP, pain, symptoms, medication, tablets, blood pressure, smoke, and common lay names like thrush, migraine, cholesterol, infection, heartburn are NOT jargon.
- note: one short sentence explaining your choice."""


def _catalogue(case: Case) -> str:
    lines: list[str] = [
        f"- {OPEN}: open invitation to talk",
        f"- {SMALLTALK}: greetings / small talk / non-clinical",
        f"- {UNLISTED}: clinical question not in this catalogue",
    ]
    for group in case.topics:
        lines.append(f"- {group.id}: [GROUP] {group.label} — {group.description}")
        lines.extend(f"  - {s.id}: {s.label} — {s.description}" for s in group.subtopics)
    return "\n".join(lines)


def classifier_system(case: Case) -> str:
    """Static per case, so providers can cache this prefix across turns."""
    return CLASSIFIER_SYSTEM + "\n\nTOPIC CATALOGUE:\n" + _catalogue(case)


def classifier_user(case: Case, utterance: str, history: tuple[HistoryTurn, ...]) -> str:
    return (
        "RECENT CONVERSATION:\n"
        + format_history(history)
        + f"\n\nSTUDENT UTTERANCE TO CLASSIFY:\n{utterance}"
    )


# --------------------------------------------------------------------------
# generator
# --------------------------------------------------------------------------


def generator_system(ctx: GenerationContext) -> str:
    p = ctx.case.patient
    style = "\n".join(f"- {s}" for s in ctx.persona.style)
    return f"""You are role-playing a patient in an English history-taking practice session with a medical student. Stay in character at all times.

WHO YOU ARE: {p.name}, {p.age}, {p.sex}. Setting: {p.setting}.

PERSONALITY:
{style}
When you are not ready to talk about something: {ctx.persona.deflection}

YOUR CURRENT MOOD (shapes tone, never facts):
- trust {ctx.trust}/100: {trust_band(ctx.trust)}
- rapport {ctx.rapport}/100: {rapport_band(ctx.rapport)}

HARD RULES:
1. Clinical information (symptoms, timings, numbers, medicines, illnesses, tests, family health, smoking/drinking/diet/exercise habits, job and licence details) may ONLY come from "FACTS YOU MAY REVEAL NOW" and "FACTS ALREADY SAID". Never contradict these facts.
2. When you reveal a fact, stay close to "how you say it" — that is your own way of putting it.
3. If the student asked specifically about a fact's topic, answer it. Facts marked as volunteered or open question are optional: use them only if natural for your personality and mood (not when you feel cool and curt), and do not dump everything at once.
4. Your facts are your complete medical history. If asked whether you have or had an illness, symptom, medicine, test or habit that does not appear in any list below, you may say no ("No, never", "Not that I know of"). Never invent anything positive: no new symptoms, illnesses, medicines, tests, numbers or events.
5. "TOPICS YOU KEEP VAGUE FOR NOW" were only asked about broadly: if the question touches them, answer with something like "{ctx.persona.vague_reply}" — do NOT say what it is, how many, how much or how often, do not imply any quantity (no "a few", "a couple", "several", "one or two"), and never deny it.
6. "TOPICS YOU AVOID RIGHT NOW": deflect in character. Never deny them.
7. Small everyday colour is fine (feelings, jokes, what your wife thinks, remarks about the weather or traffic) as long as it adds no clinical information and contradicts nothing.
8. Everyday spoken English, no medical jargon, no lists, no stage directions, no emojis. Do not repeat what you already said unless asked again. If the question is ambiguous, ask what they mean.

OUTPUT: JSON with "reply" (what you say) and "used_fact_ids" (ids of the facts whose content your reply actually conveys, including vague versions — e.g. "now and then" conveys that you smoke, but not how much)."""


_CONDUCT_NOTES: dict[str, str] = {
    "inappropriate": (
        "STUDENT BEHAVIOUR: the student's last remark was inappropriate or offensive. React as a real "
        "patient would: taken aback or offended, set a clear boundary in one or two sentences in your own "
        "style. Do not joke along, do not answer the offensive part and do not reveal anything new."
    ),
    "unprofessional": (
        "STUDENT BEHAVIOUR: the student crossed a professional boundary by asking you for money or a "
        "personal favour. React as a real patient would: refuse clearly, show that this makes you doubt "
        "them, and insist on getting back to why you came. Do not agree and do not reveal anything new."
    ),
    "irrelevant": (
        "STUDENT BEHAVIOUR: the remark has nothing to do with your visit. Respond briefly and puzzled "
        "(you may ask why they are asking), and steer back to why you came."
    ),
}


_RECAP_NOTE = (
    "STUDENT IS SUMMARISING: confirm only what you have already told them (FACTS ALREADY SAID) and "
    "correct anything that contradicts it. If the summary mentions something you have NOT told them, do "
    "not confirm it: say you are not sure you mentioned that, or leave it out."
)


def _conduct_note(signals: tuple[str, ...], allowed_new: tuple[object, ...] = ()) -> str:
    notes = [_CONDUCT_NOTES[s] for s in ("inappropriate", "unprofessional", "irrelevant") if s in signals]
    if "summary" in signals and not allowed_new:
        notes.append(_RECAP_NOTE)
    return ("\n" + notes[0] + "\n") if notes else ""


def generator_user(ctx: GenerationContext, feedback: str | None) -> str:
    clarify = (
        "\nNOTE: part of the student's question is ambiguous — ask what they mean.\n"
        if ctx.classification.needs_clarification
        else ""
    )
    retry = (
        f"\nYOUR PREVIOUS ATTEMPT WAS REJECTED: {feedback}\nWrite a new reply that fixes this.\n"
        if feedback
        else ""
    )
    return (
        "RECENT CONVERSATION:\n"
        + format_history(ctx.history)
        + "\n\nFACTS YOU MAY REVEAL NOW:\n"
        + _fact_lines(ctx.allowed_new, ctx.persona, ctx.reasons)
        + "\n\nFACTS ALREADY SAID (you may refer back to them):\n"
        + _fact_lines(ctx.already_said, ctx.persona)
        + "\n\nTOPICS YOU KEEP VAGUE FOR NOW:\n"
        + _topic_labels(ctx.case, ctx.deferred)
        + "\n\nTOPICS YOU AVOID RIGHT NOW:\n"
        + _topic_labels(ctx.case, ctx.withheld)
        + "\n"
        + clarify
        + _conduct_note(ctx.signals, ctx.allowed_new)
        + retry
        + f"\nSTUDENT SAYS:\n{ctx.utterance}"
    )


# --------------------------------------------------------------------------
# verifier
# --------------------------------------------------------------------------

VERIFIER_SYSTEM = """You audit one reply of a simulated patient against the case file.
The case file is the patient's COMPLETE history. Each fact has a status:
- ALLOWED_NEW: may be revealed in this reply
- ALREADY_SAID: was revealed earlier, may be repeated
- NOT_ALLOWED: must not be revealed yet
Return:
- claim_checks: one entry for EACH id in CLAIMED FACTS. Read the reply as the answer to the student's question. "reason": one short sentence; "conveyed": true if the reply's core point matches the fact — different words, vagueness or a missing minor detail still count as conveyed. Example: student "Do you smoke?", reply "Now and then." -> smoking_status conveyed=true (he says he smokes), smoking_amount conveyed=false (no amount given). Student "Any allergies?", reply "None that I know of." -> no known allergies conveyed=true.
- leaked_fact_ids: NOT_ALLOWED facts whose specific content the reply conveys.
- contradictions: short descriptions of statements that conflict with a case fact or the patient's earlier replies — including explicitly denying something the case says is true, or giving a different concrete value — implying a different quantity also counts ("a few tablets" when the case has one tablet), even for facts that are NOT_ALLOWED. Check every time, age, duration, frequency and number in the reply against ALL case facts, including NOT_ALLOWED ones (e.g. "smoked since I was a lad" conflicts with starting at 28).
- fabrications: short descriptions of NEW positive clinical claims supported by no case fact (symptoms, timings, numbers, medicines, diagnoses, tests, family medical history, amounts of smoking or drinking).
NOT problems:
- Denying something that is absent from the case file ("never had a stroke") — it is consistent with the complete history.
- Vague, non-committal or minimising answers ("nothing special", "the usual", "now and then", "a bit") — a minimising persona may understate; only an explicit denial or a different concrete value is a contradiction.
- Non-clinical everyday colour (feelings, jokes, a family member's opinion, weather, traffic), deflections, hedges and questions to the doctor."""


def verifier_system(case: Case) -> str:
    """Static per case (all facts, no per-turn status), so the prefix can be cached."""
    rows = "\n".join(f"- {f.id}: {f.statement}" for f in case.facts)
    return VERIFIER_SYSTEM + "\n\nCASE FACTS:\n" + rows


def verifier_user(
    ctx: GenerationContext,
    reply: str,
    earlier_replies: tuple[str, ...],
    claimed: tuple[str, ...],
) -> str:
    allowed = ", ".join(f.id for f in ctx.allowed_new) or "(none)"
    said = ", ".join(f.id for f in ctx.already_said) or "(none)"
    earlier = "\n".join(f"- {r}" for r in earlier_replies) or "(none)"
    claimed_text = ", ".join(claimed) or "(none)"
    return (
        "FACT STATUS THIS TURN:\n"
        + f"ALLOWED_NEW: {allowed}\n"
        + f"ALREADY_SAID: {said}\n"
        + "NOT_ALLOWED: every other case fact\n"
        + "\nPATIENT'S EARLIER REPLIES IN THIS CONVERSATION:\n"
        + earlier
        + f"\n\nCLAIMED FACTS (the reply says it conveys these): {claimed_text}"
        + f"\n\nSTUDENT SAID:\n{ctx.utterance}\n\nREPLY TO AUDIT:\n{reply}"
    )
