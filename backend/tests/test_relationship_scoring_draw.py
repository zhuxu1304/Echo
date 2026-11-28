from __future__ import annotations

import pytest

from app.analysis.scoring import COMMUNICATION_BASE, HISTORY_MAX, score_branch
from app.engine.draw import DrawError, DrawOverrides, draw_session
from app.engine.relationship import (
    detect_repeat,
    rapport_band,
    trust_band,
    turn_signals,
    update_relationship,
)
from app.engine.state import BranchState, build_state
from app.engine.types import Classification, RelationshipUpdate
from tests.conftest import make_exchange


def state(trust=50, rapport=50, disclosed=(), counts=None) -> BranchState:
    return BranchState(
        disclosed=frozenset(disclosed),
        asked_topics=frozenset(),
        trust=trust,
        rapport=rapport,
        signal_counts=counts or {},
    )


def with_rel(ex, signals, trust, rapport):
    rel = RelationshipUpdate(signals=signals, trust_after=trust, rapport_after=rapport)
    return ex.model_copy(update={"relationship": rel})


class TestRelationship:
    def test_persona_weights_override_base(self, case, downplayer):
        up = update_relationship(downplayer, ("empathy",), state(55, 50))
        assert up.deltas["empathy"] == (8, 5)  # downplayer override
        assert (up.trust_after, up.rapport_after) == (63, 55)

    def test_base_weights_apply_without_override(self, case, downplayer):
        up = update_relationship(downplayer, ("jargon",), state(55, 50))
        assert (up.trust_after, up.rapport_after) == (51, 47)

    def test_values_are_clamped(self, case):
        embarrassed = case.persona("embarrassed")
        up = update_relationship(embarrassed, ("judgemental", "dismissive"), state(5, 5))
        assert (up.trust_after, up.rapport_after) == (0, 0)
        up = update_relationship(embarrassed, ("empathy",), state(98, 99))
        assert (up.trust_after, up.rapport_after) == (100, 100)

    def test_positive_signals_are_capped_per_branch(self, case, downplayer):
        up = update_relationship(downplayer, ("introduction",), state(55, 50, counts={"introduction": 1}))
        assert up.deltas["introduction"] == (0, 0) and up.trust_after == 55

    def test_repeat_detection(self, case):
        cls = Classification(topics=("smoking.amount",))
        assert detect_repeat(case, cls, state(disclosed=("smoking_amount",)))
        assert not detect_repeat(case, cls, state())
        assert not detect_repeat(case, Classification(topics=("smoking",)), state(disclosed=("smoking_status",)))

    def test_turn_signals_merge_empathy_and_repeat(self, case):
        cls = Classification(
            topics=("smoking.amount",), empathy=True,
            signals=("jargon", "open_question", "bogus"), jargon_terms=("pack-years",),
        )
        sig = turn_signals(case, cls, state(disclosed=("smoking_amount",)), "Is it about 30 pack-years?")
        assert sig == ("jargon", "empathy", "repeat")

    def test_open_re_ask_for_detail_is_not_a_repeat(self, case):
        cls = Classification(topics=("smoking.amount",))
        sig = turn_signals(case, cls, state(disclosed=("smoking_amount",)), "Can you tell me more about your smoking?")
        assert sig == ("open_question",)

    def test_jargon_needs_evidence_in_the_utterance(self, case):
        no_evidence = Classification(signals=("jargon",))
        assert "jargon" not in turn_signals(case, no_evidence, state(), "Hello, I'm Dr Lee.")
        lay_word = Classification(signals=("jargon",), jargon_terms=("Dr",))
        assert "jargon" not in turn_signals(case, lay_word, state(), "Hello, I'm Dr Lee.")
        lay_condition = Classification(signals=(), jargon_terms=("thrush",))
        assert "jargon" not in turn_signals(case, lay_condition, state(), "Have you had any thrush?")
        real = Classification(signals=(), jargon_terms=("dyspnoea",))
        assert "jargon" in turn_signals(case, real, state(), "Any dyspnoea on exertion?")

    def test_classifier_open_question_label_is_overridden_by_grammar(self, case):
        cls = Classification(topics=("smoking.status",), signals=("open_question",))
        assert "open_question" not in turn_signals(case, cls, state(), "Do you smoke?")

    def test_state_replays_relationship_along_path(self):
        a = with_rel(make_exchange(), ("empathy",), 63, 55)
        b = with_rel(make_exchange(parent_id=a.id), ("jargon",), 59, 52)
        st = build_state((a, b), initial=(55, 50))
        assert (st.trust, st.rapport) == (59, 52)
        assert st.signal_counts == {"empathy": 1, "jargon": 1}
        assert build_state((), initial=(41, 42)).trust == 41

    def test_bands(self):
        assert trust_band(10).startswith("guarded")
        assert trust_band(50).startswith("neutral")
        assert trust_band(90).startswith("trusting")
        assert rapport_band(10).startswith("cool")
        assert rapport_band(50) == "polite"
        assert rapport_band(90).startswith("warm")


class TestScoring:
    def test_empty_branch(self, case):
        card = score_branch(case, (), (55, 50))
        assert card.history_points == 0
        assert card.communication_points == COMMUNICATION_BASE
        assert card.final_trust == 55 and card.turns == 0
        assert card.grade == "Needs practice"
        assert "Chest discomfort: Triggers" in {m.topic_label for m in card.missed_key_areas}

    def test_history_is_weighted(self, case):
        ex = make_exchange(said=("pain_trigger",))  # weight 3
        card = score_branch(case, (ex,), (50, 50))
        total = sum(f.weight for f in case.facts)
        assert card.confirmed_weight == 3
        assert card.history_points == round(HISTORY_MAX * 3 / total)
        assert "Chest discomfort: Triggers" not in {m.topic_label for m in card.missed_key_areas}

    def test_communication_items_capped_and_located(self, case):
        a = with_rel(make_exchange(student="Hi, I'm Dr Lee"), ("introduction", "empathy"), 60, 60)
        b = with_rel(make_exchange(student="again", parent_id=a.id), ("introduction", "jargon"), 58, 57)
        card = score_branch(case, (a, b), (50, 50))
        labels = [(i.signal, i.turn_number, i.points) for i in card.items]
        assert labels == [("introduction", 1, 4), ("empathy", 1, 3), ("jargon", 2, -2)]
        assert card.communication_points == COMMUNICATION_BASE + 5
        assert (card.final_trust, card.final_rapport) == (58, 57)


class TestDraw:
    def test_same_seed_same_draw(self, library):
        from app.case.loader import load_cases
        from tests.conftest import CASE_FILE, PERSONA_FILE

        cases = load_cases(CASE_FILE.parent, PERSONA_FILE)
        first = draw_session(cases, DrawOverrides(seed=1234))
        assert first == draw_session(cases, DrawOverrides(seed=1234))
        persona = cases[first.case_id].persona(first.persona_id)
        assert persona.initial_trust[0] <= first.initial_trust <= persona.initial_trust[1]

    def test_draws_cover_cases_and_personas(self):
        from app.case.loader import load_cases
        from tests.conftest import CASE_FILE, PERSONA_FILE

        cases = load_cases(CASE_FILE.parent, PERSONA_FILE)
        draws = [draw_session(cases, DrawOverrides(seed=s)) for s in range(200)]
        assert {d.case_id for d in draws} == set(cases)
        assert len({d.persona_id for d in draws}) == 5

    def test_overrides_and_errors(self, case):
        cases = {case.id: case}
        d = draw_session(cases, DrawOverrides(persona_id="skeptic", initial_trust=10, initial_rapport=90))
        assert (d.case_id, d.persona_id, d.initial_trust, d.initial_rapport) == (case.id, "skeptic", 10, 90)
        with pytest.raises(DrawError):
            draw_session(cases, DrawOverrides(case_id="nope"))
        with pytest.raises(DrawError):
            draw_session(cases, DrawOverrides(persona_id="nope"))
        with pytest.raises(DrawError):
            draw_session({})


def test_downplayer_concerns_need_more_than_introduction_and_open_questions(case, downplayer):
    """Calibration guard: an introduction plus a couple of open questions must not unlock L3."""
    best_start = downplayer.initial_trust[1]
    st = state(best_start, 50)
    st1 = update_relationship(downplayer, ("introduction", "open_question"), st)
    st2 = update_relationship(downplayer, ("open_question",), state(st1.trust_after, 50, counts={"introduction": 1, "open_question": 1}))
    assert st2.trust_after < downplayer.trust_threshold
    # ...while one empathic remark from the top of the start range is enough.
    with_empathy = update_relationship(downplayer, ("empathy",), state(best_start, 50))
    assert with_empathy.trust_after >= downplayer.trust_threshold
