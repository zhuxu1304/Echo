"""Regression tests for the five issues found in the full browser run (2026-11-28)."""

from __future__ import annotations

import pytest

from app.case.models import OPEN
from app.engine.disclosure import decide
from app.engine.pipeline import PipelineComponents, run_turn
from app.engine.question_form import is_confirmation_only, is_stacked
from app.engine.relationship import turn_signals
from app.engine.state import BranchState
from app.engine.types import Classification, GenerationResult, Verification
from app.llm import prompts
from tests.conftest import make_exchange
from tests.test_pipeline import ScriptedGenerator, ScriptedVerifier


def _state(turns: int = 0, disclosed: tuple[str, ...] = ()) -> BranchState:
    return BranchState(disclosed=frozenset(disclosed), asked_topics=frozenset(), turns=turns)


# 1. "Tell me more about what you've been feeling" after the opener -------------


def test_open_follow_up_targets_presenting_complaint(case, downplayer):
    after_opener = decide(case, downplayer, Classification(topics=(OPEN,)), _state(turns=1, disclosed=("visit_wife",)))
    assert {"pain_character", "pain_site", "pain_trigger"} <= set(after_opener.allowed_new)
    assert "pain_radiation" not in after_opener.allowed_new  # L2 still needs a specific question


def test_opener_itself_still_reveals_only_l0(case, downplayer):
    opener = decide(case, downplayer, Classification(topics=(OPEN,)), _state(turns=0))
    assert opener.allowed_new == ("visit_wife",)


def test_every_case_declares_a_valid_presenting_group():
    from app.case.loader import load_cases
    from tests.conftest import CASE_FILE, PERSONA_FILE

    for c in load_cases(CASE_FILE.parent, PERSONA_FILE).values():
        assert c.presenting_group and c.is_group(c.presenting_group)


# 2. two questions are not "stacked" ------------------------------------------


@pytest.mark.parametrize(
    "utterance, stacked",
    [
        ("When did it first start, and how long does each episode last?", False),
        ("Does it spread? Is it worse at night?", False),
        ("Where is it? When did it start? What makes it better?", True),
    ],
)
def test_stacked_counts_questions(utterance, stacked):
    assert is_stacked(utterance) is stacked


def test_classifier_stacked_label_is_overridden(case):
    cls = Classification(topics=("pain.onset", "pain.duration"), signals=("stacked",))
    utterance = "When did it first start, and how long does each episode last?"
    assert "stacked" not in turn_signals(case, cls, _state(), utterance)


# 3. vague replies must not imply a quantity ----------------------------------


def test_vague_rule_forbids_quantities_and_verifier_checks_them(case, downplayer):
    from app.engine.ports import GenerationContext

    ctx = GenerationContext(
        case=case, persona=downplayer, utterance="Any medication?", history=(),
        classification=Classification(topics=("meds",)), allowed_new=(), already_said=(),
        withheld=(), reasons={}, deferred=(case.fact("meds_current"),),
    )
    assert '"a few"' in prompts.generator_system(ctx)
    assert "implying a different quantity" in prompts.VERIFIER_SYSTEM


# 4. a summary is never a "repeat" --------------------------------------------


def test_summary_is_not_penalised_as_repeat(case):
    cls = Classification(topics=("pain.radiation", "pain.onset"), signals=("summary",))
    sig = turn_signals(case, cls, _state(disclosed=("pain_radiation", "pain_onset")),
                       "So it goes into your left arm and started three months ago. Have I got that right?")
    assert "summary" in sig and "repeat" not in sig


# 5. a recap cannot credit facts the patient never said -----------------------


@pytest.mark.parametrize(
    "utterance, only_confirmation",
    [
        ("So it's in the middle of your chest. Have I got that right?", True),
        ("So it's in the middle of your chest.", True),
        ("So it's in the middle of your chest. Does it spread anywhere?", False),
    ],
)
def test_confirmation_only_detection(utterance, only_confirmation):
    assert is_confirmation_only(utterance) is only_confirmation


def _summary_components(case, used: tuple[str, ...]):
    class Clf:
        async def classify(self, case_, utterance, history):
            return Classification(topics=("pain.site", "pain.trigger"), signals=("summary",))

    gen = ScriptedGenerator([
        GenerationResult(reply="That's about the size of it.", used_fact_ids=used),
        GenerationResult(reply="The arm bit, yes. Not sure I said the rest.", used_fact_ids=()),
    ])
    return PipelineComponents(Clf(), gen, ScriptedVerifier([Verification(), Verification()])), gen


async def test_recap_does_not_credit_unsaid_facts(case, downplayer):
    path = (make_exchange(topics=("pain.radiation",), said=("pain_radiation",)),)
    comps, gen = _summary_components(case, ("pain_site", "pain_trigger"))
    utterance = "So: tightness in the middle of your chest on the stairs. Have I got that right?"
    out = await run_turn(case, downplayer, path, utterance, comps)
    assert out.disclosure.allowed_new == ()
    assert out.attempts[0].illegal_fact_ids == ("pain_site", "pain_trigger")  # confirming them = leak
    assert out.said_fact_ids == ()
    user_prompt = prompts.generator_user(gen.contexts[0], None)
    assert "STUDENT IS SUMMARISING" in user_prompt


async def test_summary_with_a_real_question_still_discloses(case, downplayer):
    comps, _ = _summary_components(case, ("pain_site",))
    utterance = "So it's been three months. Where exactly do you feel it?"
    out = await run_turn(case, downplayer, (), utterance, comps)
    assert "pain_site" in out.disclosure.allowed_new
