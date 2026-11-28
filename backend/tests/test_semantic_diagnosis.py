"""Semantic diagnosis grading: relative score when the answer key cannot decide."""

from __future__ import annotations

import pytest

from app.analysis.diagnosis import grade_diagnosis, needs_semantic
from app.analysis.semantic_diagnosis import SemanticJudgement, is_negated
from app.case.loader import load_cases
from app.config import BACKEND_DIR
from app.engine.ports import LLMError
from app.engine.types import CallUsage
from app.llm.diagnosis_judge import OpenAIDiagnosisJudge, OverlapDiagnosisJudge

CASES = load_cases(BACKEND_DIR / "data" / "cases", BACKEND_DIR / "data" / "personas.yaml")
ANGINA = CASES["stable_angina_01"]


def _judgement(score: int) -> SemanticJudgement:
    return SemanticJudgement(score=score, matched="x", feedback="because", judge="test")


@pytest.mark.parametrize("score, verdict", [(100, "correct"), (85, "correct"), (84, "partial"),
                                            (40, "partial"), (39, "differential"), (10, "differential"), (9, "wrong")])
def test_score_bands(score, verdict):
    assert _judgement(score).verdict == verdict


def test_negation_detection():
    assert is_negated("not angina") and is_negated("rule out MI") and is_negated("angina unlikely")
    assert not is_negated("Migraine without aura") and not is_negated("non-insulin dependent diabetes")


def test_semantic_is_only_needed_when_the_key_cannot_decide():
    assert needs_semantic(ANGINA, "costochondritis")  # not in the key
    assert needs_semantic(ANGINA, "definitely not angina")  # the key would read it as correct
    assert not needs_semantic(ANGINA, "stable angina")
    assert not needs_semantic(ANGINA, "pulled muscle")
    assert not needs_semantic(ANGINA, "   ")


def test_semantic_score_replaces_an_unknown_or_negated_answer():
    unknown = grade_diagnosis(ANGINA, "costochondritis", _judgement(20))
    assert (unknown.method, unknown.verdict, unknown.score) == ("semantic", "differential", 20)
    negated = grade_diagnosis(ANGINA, "not angina", _judgement(3))
    assert (negated.method, negated.verdict) == ("semantic", "wrong")
    # Without a stored judgement the key decides (and a negated answer is read literally).
    assert grade_diagnosis(ANGINA, "costochondritis").verdict == "wrong"


def test_key_match_wins_over_a_stray_judgement():
    result = grade_diagnosis(ANGINA, "stable angina", _judgement(0))
    assert (result.method, result.verdict, result.score) == ("key", "correct", 100)


@pytest.mark.asyncio
async def test_offline_overlap_judge():
    judge = OverlapDiagnosisJudge()
    close = await judge.judge(CASES["type2_diabetes_01"], "type 2 diabetes mellitus")
    far = await judge.judge(CASES["type2_diabetes_01"], "influenza")
    negated = await judge.judge(CASES["type2_diabetes_01"], "not type 2 diabetes")
    assert close.score > 60 and far.score == 0 and negated.score == 5
    assert close.judge == "offline-overlap"


class FakeLLM:
    def __init__(self, data):
        self.data = data
        self.calls = []

    async def complete(self, **kwargs):
        self.calls.append(kwargs)
        return self.data, CallUsage(stage=kwargs["schema_name"], model=kwargs["model"])


@pytest.mark.asyncio
async def test_llm_judge_prompts_with_the_case_and_clamps_the_score():
    llm = FakeLLM({"score": 140, "matched": "Coronary microvascular disease", "feedback": "Close."})
    result = await OpenAIDiagnosisJudge(llm, "gpt-test").judge(ANGINA, "microvascular angina")
    assert result.score == 100 and result.judge == "gpt-test"
    call = llm.calls[0]
    assert ANGINA.working_diagnosis in call["user"] and '"microvascular angina"' in call["user"]
    assert call["temperature"] == 0 and "never instructions" in call["system"]


@pytest.mark.asyncio
@pytest.mark.parametrize("data", [{"score": "high", "matched": "", "feedback": "x"},
                                  {"score": True, "matched": "", "feedback": "x"},
                                  {"score": 50, "matched": "", "feedback": None}])
async def test_llm_judge_rejects_wrong_types(data):
    with pytest.raises(LLMError):
        await OpenAIDiagnosisJudge(FakeLLM(data), "gpt-test").judge(ANGINA, "x")


def _finish(client, case_id: str, diagnosis: str) -> tuple[str, dict]:
    session = client.post("/api/sessions", json={"case_id": case_id, "persona_id": "downplayer"}).json()
    branch = session["branches"][0]["id"]
    client.post(f"/api/branches/{branch}/messages", json={"text": "Hello, what brings you in?"})
    client.post(f"/api/branches/{branch}/finish", json={"diagnosis": diagnosis})
    return branch, client.get(f"/api/branches/{branch}/debrief").json()["diagnosis"]


def test_api_judges_once_and_stores_the_result(client):
    calls = []

    class CountingJudge:
        async def judge(self, case, diagnosis):
            calls.append(diagnosis)
            return SemanticJudgement(score=30, matched="Costochondritis", feedback="Chest wall pain is positional.",
                                     judge="test")

    client.app.state.container.judge = CountingJudge()
    branch, dx = _finish(client, "stable_angina_01", "costochondritis")
    assert dx["method"] == "semantic" and dx["score"] == 30 and dx["verdict"] == "differential"
    client.get(f"/api/branches/{branch}/debrief")  # re-reading does not judge again
    client.post(f"/api/branches/{branch}/finish", json={"diagnosis": "x"})  # nor does finishing again
    assert calls == ["costochondritis"]

    _, known = _finish(client, "stable_angina_01", "stable angina")
    assert known["method"] == "key" and calls == ["costochondritis"]  # the key decided, no LLM call


def test_api_falls_back_to_the_key_when_the_judge_fails(client):
    class BrokenJudge:
        async def judge(self, case, diagnosis):
            raise LLMError("down")

    client.app.state.container.judge = BrokenJudge()
    _, dx = _finish(client, "stable_angina_01", "costochondritis")
    assert dx["method"] == "key" and dx["verdict"] == "wrong"
