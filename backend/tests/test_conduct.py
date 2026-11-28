"""Inappropriate and off-topic remarks must cost trust, rapport and score."""

from __future__ import annotations

from app.analysis.scoring import COMMUNICATION_BASE, score_branch
from app.engine.ports import GenerationContext
from app.engine.relationship import update_relationship
from app.engine.state import BranchState
from app.engine.types import Classification, RelationshipUpdate
from app.llm import prompts
from app.llm.mock_components import KeywordClassifier
from tests.conftest import make_exchange


def _state(trust: int, rapport: int) -> BranchState:
    return BranchState(disclosed=frozenset(), asked_topics=frozenset(), trust=trust, rapport=rapport)


def test_inappropriate_remark_drops_trust_and_rapport(case, downplayer):
    up = update_relationship(downplayer, ("inappropriate",), _state(60, 69))
    assert (up.trust_after, up.rapport_after) == (48, 54)  # downplayer: -12 / -15


def test_personas_differ_in_sensitivity(case):
    embarrassed = case.persona("embarrassed")
    up = update_relationship(embarrassed, ("inappropriate",), _state(60, 69))
    assert (up.trust_after, up.rapport_after) == (40, 44)
    impatient = case.persona("impatient")
    up = update_relationship(impatient, ("irrelevant",), _state(60, 69))
    assert (up.trust_after, up.rapport_after) == (60, 66)  # only a little rapport


def test_off_topic_is_neutral_by_default(case, downplayer):
    up = update_relationship(downplayer, ("irrelevant",), _state(60, 69))
    assert (up.trust_after, up.rapport_after) == (60, 69)


def test_repeated_offence_is_not_capped(case, downplayer):
    st = _state(60, 69)
    for _ in range(3):
        up = update_relationship(downplayer, ("inappropriate",), st)
        st = _state(up.trust_after, up.rapport_after)
    assert (st.trust, st.rapport) == (24, 24)


def test_inappropriate_remark_costs_score(case):
    rel = RelationshipUpdate(signals=("inappropriate", "irrelevant"))
    ex = make_exchange(student="suck my D!").model_copy(update={"relationship": rel})
    card = score_branch(case, (ex,), (55, 50))
    assert [(i.signal, i.points) for i in card.items] == [("inappropriate", -10)]  # off-topic: no item
    assert card.communication_points == COMMUNICATION_BASE - 10


def _ctx(case, persona, signals) -> GenerationContext:
    return GenerationContext(
        case=case, persona=persona, utterance="x", history=(),
        classification=Classification(topics=("smalltalk",)),
        allowed_new=(), already_said=(), withheld=(), reasons={}, signals=signals,
    )


def test_generator_is_told_to_react_to_offence(case, downplayer):
    user = prompts.generator_user(_ctx(case, downplayer, ("inappropriate",)), None)
    assert "inappropriate or offensive" in user and "Do not joke along" in user
    user = prompts.generator_user(_ctx(case, downplayer, ("irrelevant",)), None)
    assert "nothing to do with your visit" in user
    assert "STUDENT BEHAVIOUR" not in prompts.generator_user(_ctx(case, downplayer, ("empathy",)), None)


async def test_offline_classifier_flags_offence_and_off_topic(case):
    clf = KeywordClassifier()
    assert "inappropriate" in (await clf.classify(case, "suck my D!", ())).signals
    off = await clf.classify(case, "What do you think about bitcoin?", ())
    assert "irrelevant" in off.signals


def test_offence_through_api_lowers_trust(client):
    body = {"case_id": "stable_angina_01", "persona_id": "downplayer", "initial_trust": 55, "initial_rapport": 60}
    s = client.post("/api/sessions", json=body).json()
    ex = client.post(f"/api/branches/{s['branches'][0]['id']}/messages", json={"text": "suck my D!"}).json()
    rel = ex["debug"]["relationship"]
    assert "inappropriate" in rel["signals"]
    assert (rel["trust_after"], rel["rapport_after"]) == (43, 45)


class TestContextGatedOpenQuestion:
    def _signals(self, case, topics, utterance, classifier_signals=()):
        from app.engine.relationship import turn_signals

        cls = Classification(topics=topics, signals=classifier_signals)
        return turn_signals(case, cls, _state(50, 50), utterance)

    def test_open_question_on_case_topic_earns_credit(self, case):
        assert "open_question" in self._signals(case, ("pain",), "Tell me more about the tightness.")

    def test_opener_and_small_talk_earn_credit(self, case):
        assert "open_question" in self._signals(case, ("open",), "What brings you in today?")
        assert "open_question" in self._signals(case, ("smalltalk",), "How are you doing today?")

    def test_unlisted_open_question_is_neutral(self, case):
        assert self._signals(case, ("unlisted",), "How do you feel about your vaccinations?") == ()

    def test_off_topic_open_question_gets_no_credit(self, case):
        sig = self._signals(case, ("smalltalk",), "What do you think about bitcoin?", ("irrelevant",))
        assert sig == ("irrelevant",)

    def test_focused_question_is_not_open(self, case):
        assert self._signals(case, ("pain.onset",), "How long has this been going on?") == ()

    def test_leading_is_decided_by_grammar_not_the_classifier(self, case):
        empathic = "I know this can feel awkward, and it's completely normal. Have you had any thrush?"
        assert "leading" not in self._signals(case, ("assoc.other",), empathic, ("empathy", "leading"))
        assert "leading" in self._signals(case, ("smoking.status",), "You don't smoke, do you?")


class TestUnprofessionalConduct:
    """Asking the patient for money or favours crosses a professional boundary."""

    RENT = "Can you please pay me the 200 rental bill for now so I can continue my treatment?"

    def test_drops_trust_and_rapport(self, case, downplayer):
        up = update_relationship(downplayer, ("unprofessional",), _state(60, 69))
        assert (up.trust_after, up.rapport_after) == (50, 61)  # base -10 / -8

    def test_costs_score(self, case):
        rel = RelationshipUpdate(signals=("unprofessional",))
        ex = make_exchange(student=self.RENT).model_copy(update={"relationship": rel})
        card = score_branch(case, (ex,), (55, 50))
        assert [(i.signal, i.points) for i in card.items] == [("unprofessional", -6)]
        assert card.items[0].label == "Crossed a professional boundary"
        assert card.communication_points == COMMUNICATION_BASE - 6

    def test_is_not_capped(self, case):
        rel = RelationshipUpdate(signals=("unprofessional",))
        path = tuple(
            make_exchange(student=self.RENT).model_copy(update={"relationship": rel, "id": f"e{i}"})
            for i in range(3)
        )
        assert len(score_branch(case, path, (55, 50)).items) == 3

    def test_generator_is_told_to_refuse(self, case, downplayer):
        user = prompts.generator_user(_ctx(case, downplayer, ("unprofessional",)), None)
        assert "professional boundary" in user

    def test_classifier_prompt_files_money_requests_here(self, case):
        system = prompts.classifier_system(case)
        line = next(l for l in system.splitlines() if l.strip().startswith("unprofessional ("))
        assert "money" in line
        irrelevant = next(l for l in system.splitlines() if l.strip().startswith("irrelevant ("))
        assert "asking the patient for money" not in irrelevant and "NOT irrelevant" in irrelevant

    async def test_offline_classifier_flags_money_requests(self, case):
        clf = KeywordClassifier()
        sig = (await clf.classify(case, self.RENT, ())).signals
        assert "unprofessional" in sig and "irrelevant" not in sig
        sig = (await clf.classify(case, "do you want to give me all your money for nothing?", ())).signals
        assert "unprofessional" in sig

    def test_open_question_gets_no_credit(self, case):
        from app.engine.relationship import turn_signals

        cls = Classification(topics=("smalltalk",), signals=("unprofessional",))
        sig = turn_signals(case, cls, _state(50, 50), "How about you lend me some money?")
        assert sig == ("unprofessional",)

    def test_through_api_lowers_trust(self, client):
        body = {"case_id": "stable_angina_01", "persona_id": "downplayer", "initial_trust": 55, "initial_rapport": 60}
        s = client.post("/api/sessions", json=body).json()
        ex = client.post(f"/api/branches/{s['branches'][0]['id']}/messages", json={"text": self.RENT}).json()
        rel = ex["debug"]["relationship"]
        assert "unprofessional" in rel["signals"]
        assert rel["trust_after"] < 55 and rel["rapport_after"] < 60

    def test_gets_coaching_advice(self, case):
        from app.analysis.coaching import PROBLEMS, SEVERITY

        rel = RelationshipUpdate(signals=("unprofessional",))
        ex = make_exchange(student=self.RENT).model_copy(update={"relationship": rel})
        assert score_branch(case, (ex,), (55, 50)).items[0].tip
        assert "unprofessional" in PROBLEMS and "unprofessional" in SEVERITY

    def test_patient_looks_offended(self):
        from app.engine.emotion import patient_emotion
        from app.engine.types import RelationshipUpdate as Update

        up = Update(signals=("unprofessional",), trust_before=55, trust_after=45,
                    rapport_before=60, rapport_after=52)
        assert patient_emotion("downplayer", 45, 52, up).reaction == "offended"
