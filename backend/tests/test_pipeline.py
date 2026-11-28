from __future__ import annotations

from dataclasses import dataclass, field

from app.engine.pipeline import FALLBACK_REPLY, PipelineComponents, run_turn
from app.engine.ports import GenerationContext
from app.engine.types import Classification, GenerationResult, Verification
from tests.conftest import make_exchange


@dataclass
class FixedClassifier:
    result: Classification

    async def classify(self, case, utterance, history):
        return self.result


@dataclass
class ScriptedGenerator:
    replies: list[GenerationResult]
    feedbacks: list[str | None] = field(default_factory=list)
    contexts: list[GenerationContext] = field(default_factory=list)

    async def generate(self, ctx, feedback):
        self.feedbacks.append(feedback)
        self.contexts.append(ctx)
        return self.replies[len(self.feedbacks) - 1]


@dataclass
class ScriptedVerifier:
    results: list[Verification]
    calls: int = 0

    claims: list[tuple[str, ...]] = field(default_factory=list)

    async def verify(self, ctx, reply, claimed):
        self.calls += 1
        self.claims.append(claimed)
        return self.results[self.calls - 1]


def components(cls, replies, verifications):
    gen = ScriptedGenerator(replies)
    ver = ScriptedVerifier(verifications)
    return PipelineComponents(FixedClassifier(cls), gen, ver), gen, ver


SMOKE = Classification(topics=("smoking.status",))


async def test_accepts_clean_first_attempt(case, downplayer):
    comps, gen, _ = components(
        SMOKE,
        [GenerationResult(reply="Now and then.", used_fact_ids=("smoking_status",))],
        [Verification()],
    )
    out = await run_turn(case, downplayer, (), "Do you smoke?", comps)
    assert out.patient_text == "Now and then."
    assert out.said_fact_ids == ("smoking_status",)
    assert len(out.attempts) == 1 and not out.fallback_used
    assert [f.id for f in gen.contexts[0].allowed_new] == ["smoking_status"]
    assert {"classify", "disclose", "generate_1", "verify_1", "total"} <= set(out.timings_ms)


async def test_self_reported_leak_triggers_retry_with_feedback(case, downplayer):
    comps, gen, _ = components(
        SMOKE,
        [
            GenerationResult(reply="Twenty a day.", used_fact_ids=("smoking_amount",)),
            GenerationResult(reply="Now and then.", used_fact_ids=("smoking_status",)),
        ],
        [Verification(), Verification()],
    )
    out = await run_turn(case, downplayer, (), "Do you smoke?", comps)
    assert out.patient_text == "Now and then."
    assert out.attempts[0].illegal_fact_ids == ("smoking_amount",)
    assert gen.feedbacks[0] is None
    assert "may not reveal yet" in (gen.feedbacks[1] or "")


async def test_verifier_flags_cause_fallback_after_two_failures(case, downplayer):
    bad = Verification(fabrications=("claims to take aspirin",))
    comps, _, _ = components(
        SMOKE,
        [GenerationResult(reply="x", used_fact_ids=()), GenerationResult(reply="y", used_fact_ids=())],
        [bad, bad],
    )
    out = await run_turn(case, downplayer, (), "Do you smoke?", comps)
    assert out.fallback_used
    assert out.patient_text == FALLBACK_REPLY
    assert out.said_fact_ids == ()


async def test_disputed_claims_are_not_counted(case, downplayer):
    comps, _, ver = components(
        Classification(topics=("smoking.amount",)),
        [GenerationResult(reply="Yeah, I smoke.", used_fact_ids=("smoking_status", "smoking_amount"))],
        [Verification(disputed_fact_ids=("smoking_amount",))],
    )
    out = await run_turn(case, downplayer, (), "How many a day?", comps)
    assert out.said_fact_ids == ("smoking_status",)
    assert ver.claims == [("smoking_status", "smoking_amount")]  # verifier sees the claims


async def test_verifier_omission_does_not_undercount(case, downplayer):
    # Regression: a verifier that simply does not mention a pertinent negative
    # must not drop it from the confirmed facts.
    comps, _, _ = components(
        Classification(topics=("allergy.drugs",)),
        [GenerationResult(reply="No allergies that I know of.", used_fact_ids=("allergy_none",))],
        [Verification()],
    )
    out = await run_turn(case, downplayer, (), "Any allergies?", comps)
    assert out.said_fact_ids == ("allergy_none",)


async def test_unchecked_verifier_falls_back_to_self_report(case, downplayer):
    comps, _, _ = components(
        SMOKE,
        [GenerationResult(reply="I do.", used_fact_ids=("smoking_status",))],
        [Verification(checked=False, error="timeout")],
    )
    out = await run_turn(case, downplayer, (), "Do you smoke?", comps)
    assert out.said_fact_ids == ("smoking_status",)


async def test_already_said_facts_may_be_repeated_but_not_counted_new(case, downplayer):
    path = (make_exchange(topics=("smoking.status",), said=("smoking_status",)),)
    comps, gen, _ = components(
        SMOKE,
        [GenerationResult(reply="Like I said, I smoke.", used_fact_ids=("smoking_status",))],
        [Verification()],
    )
    out = await run_turn(case, downplayer, path, "So you smoke?", comps)
    assert not out.fallback_used
    assert out.said_fact_ids == ()
    assert [f.id for f in gen.contexts[0].already_said] == ["smoking_status"]


async def test_unknown_fact_ids_from_generator_do_not_crash(case, downplayer):
    # Regression: an invented id ("medications_regular") used to raise KeyError -> HTTP 400.
    comps, gen, _ = components(
        Classification(topics=("meds",)),
        [GenerationResult(reply="Nothing special.", used_fact_ids=("medications_regular",))],
        [Verification()],
    )
    out = await run_turn(case, downplayer, (), "Any medication?", comps)
    assert not out.fallback_used
    assert out.attempts[0].illegal_fact_ids == ()
    assert out.said_fact_ids == ()
