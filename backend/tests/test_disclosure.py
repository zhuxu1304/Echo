from __future__ import annotations

from app.case.models import OPEN, SMALLTALK, UNLISTED, Case, Persona
from app.engine.disclosure import decide
from app.engine.state import EMPTY_STATE, build_state
from app.engine.types import Classification
from tests.conftest import make_exchange


def ask(case: Case, persona: Persona, *topics: str, trust: int = 50, path=()):
    cls = Classification(topics=topics)
    state = build_state(path) if path else EMPTY_STATE
    return decide(case, persona, cls, state, trust=trust)


class TestSmokingScenario:
    def test_broad_question_reveals_status_only(self, case, downplayer):
        d = ask(case, downplayer, "smoking")
        assert d.allowed_new == ("smoking_status",)

    def test_status_question_reveals_status_only(self, case, downplayer):
        assert ask(case, downplayer, "smoking.status").allowed_new == ("smoking_status",)

    def test_specific_amount_question_reveals_amount_and_implies_status(self, case, downplayer):
        d = ask(case, downplayer, "smoking.amount")
        assert set(d.allowed_new) == {"smoking_status", "smoking_amount"}
        assert "smoking_duration" not in d.allowed_new
        assert d.reasons["smoking_status"] == "implied by smoking_amount"

    def test_already_disclosed_facts_are_not_new(self, case, downplayer):
        path = (make_exchange(topics=("smoking.status",), said=("smoking_status",)),)
        d = ask(case, downplayer, "smoking.amount", path=path)
        assert d.allowed_new == ("smoking_amount",)


class TestLevels:
    def test_open_question_unlocks_only_l0_for_downplayer(self, case, downplayer):
        assert ask(case, downplayer, OPEN).allowed_new == ("visit_wife",)

    def test_open_question_anxious_volunteers_more(self, case, anxious):
        d = ask(case, anxious, OPEN)
        assert set(d.allowed_new) == {
            "visit_wife",
            "pain_character",
            "family_cardiac",
            "ice_concern_heart",
        }

    def test_group_question_does_not_unlock_l2(self, case, downplayer):
        d = ask(case, downplayer, "pain")
        assert set(d.allowed_new) == {"pain_character", "pain_site", "pain_trigger"}

    def test_subtopic_unlocks_l2(self, case, downplayer):
        assert ask(case, downplayer, "pain.radiation").allowed_new == ("pain_radiation",)

    def test_compound_question_unlocks_each_topic(self, case, downplayer):
        d = ask(case, downplayer, "pain.radiation", "assoc.sweat_nausea")
        assert set(d.allowed_new) == {"pain_radiation", "assoc_sweat_nausea"}

    def test_smalltalk_and_unlisted_unlock_nothing(self, case, downplayer):
        assert ask(case, downplayer, SMALLTALK, UNLISTED, "bogus").allowed_new == ()


class TestPersonaOverrides:
    def test_downplayer_hides_medication_behind_broad_question(self, case, downplayer):
        assert ask(case, downplayer, "meds").allowed_new == ()

    def test_neutral_medication_level_for_anxious(self, case, anxious):
        assert ask(case, anxious, "meds").allowed_new == ("meds_current",)

    def test_anxious_volunteers_father_when_pain_discussed(self, case, anxious):
        d = ask(case, anxious, "pain.radiation")
        assert {"pain_radiation", "family_cardiac", "ice_concern_heart"} <= set(d.allowed_new)

    def test_same_facts_across_personas(self, case, downplayer, anxious):
        # Specific questions yield the same fact for both personas.
        for topic in ("smoking.amount", "meds.name", "family.cardiac"):
            a = set(ask(case, downplayer, topic).allowed_new)
            b = set(ask(case, anxious, topic).allowed_new)
            assert {f.id for f in case.facts_on_topic(topic)} <= a & b


class TestTrustGate:
    def test_l3_withheld_below_threshold(self, case, downplayer):
        d = ask(case, downplayer, "ice.concerns", trust=downplayer.trust_threshold - 1)
        assert d.allowed_new == ()
        assert set(d.withheld) == {"ice_concern_licence", "ice_concern_heart"}

    def test_l3_unlocked_at_threshold(self, case, downplayer):
        d = ask(case, downplayer, "ice.concerns", trust=downplayer.trust_threshold)
        assert set(d.allowed_new) == {"ice_concern_licence", "ice_concern_heart"}
        assert d.withheld == ()

    def test_l3_requirements_follow(self, case, downplayer):
        d = ask(case, downplayer, "meds.adherence", trust=90)
        assert set(d.allowed_new) == {"meds_adherence", "meds_current"}

    def test_anxious_has_no_gate_on_concerns(self, case, anxious):
        assert "ice_concern_licence" in ask(case, anxious, "ice.concerns", trust=10).allowed_new

    def test_sensitive_group_needs_trust_for_l2(self, case):
        embarrassed = case.persona("embarrassed")
        low = ask(case, embarrassed, "smoking.amount", trust=embarrassed.sensitive_threshold - 1)
        assert low.allowed_new == () and low.withheld == ("smoking_amount",)
        ok = ask(case, embarrassed, "smoking.amount", trust=embarrassed.sensitive_threshold)
        assert set(ok.allowed_new) == {"smoking_status", "smoking_amount"}

    def test_l1_in_sensitive_group_is_not_gated(self, case):
        embarrassed = case.persona("embarrassed")
        assert ask(case, embarrassed, "smoking.status", trust=0).allowed_new == ("smoking_status",)

    def test_trust_defaults_to_branch_state(self, case, downplayer):
        from app.engine.state import BranchState
        state = BranchState(disclosed=frozenset(), asked_topics=frozenset(), trust=95)
        d = decide(case, downplayer, Classification(topics=("ice.concerns",)), state)
        assert "ice_concern_heart" in d.allowed_new


class TestBranchState:
    def test_partial_playback_is_not_counted_as_disclosed(self):
        path = (make_exchange(said=("smoking_status",), playback="partial"),)
        assert build_state(path).disclosed == frozenset()

    def test_branch_isolation_from_path(self, case, downplayer):
        # Original branch: root -> A (status) -> B (amount). Fork at A.
        root = make_exchange(topics=("smoking.status",), said=("smoking_status",))
        later = make_exchange(
            topics=("smoking.amount",), said=("smoking_amount",), parent_id=root.id
        )
        original_state = build_state((root, later))
        fork_state = build_state((root,))
        assert "smoking_amount" in original_state.disclosed
        assert "smoking_amount" not in fork_state.disclosed
        d = ask(case, downplayer, "smoking.amount", path=(root,))
        assert d.allowed_new == ("smoking_amount",)


class TestDeferred:
    def test_broad_question_defers_gated_details(self, case, downplayer):
        d = ask(case, downplayer, "meds")
        assert d.allowed_new == ()
        assert {"meds_current", "meds_name", "meds_adherence", "meds_otc"} == set(d.deferred)

    def test_deferred_excludes_unlocked_and_disclosed(self, case, anxious):
        path = (make_exchange(topics=("meds.otc",), said=("meds_otc",)),)
        d = ask(case, anxious, "meds", path=path)
        assert d.allowed_new == ("meds_current",)
        assert set(d.deferred) == {"meds_name", "meds_adherence"}

    def test_specific_questions_defer_nothing(self, case, downplayer):
        assert ask(case, downplayer, "smoking.amount").deferred == ()


def test_persona_phrasing_keeps_facts_identical(case, downplayer, anxious):
    fact = case.fact("smoking_status")
    assert downplayer.lay_of(fact) == "Now and then."
    assert anxious.lay_of(fact) != downplayer.lay_of(fact)
    assert downplayer.lay_of(case.fact("pmh_diabetes")) == case.fact("pmh_diabetes").lay
