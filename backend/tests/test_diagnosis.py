"""Final diagnosis grading and the success / failure outcome."""

from __future__ import annotations

import pytest

from app.analysis.diagnosis import decide_outcome, grade_diagnosis
from app.case.loader import load_cases
from app.config import BACKEND_DIR

CASES = load_cases(BACKEND_DIR / "data" / "cases", BACKEND_DIR / "data" / "personas.yaml")


@pytest.mark.parametrize("case_id, answer, verdict", [
    ("stable_angina_01", "Typical (stable) angina pectoris — suspected chronic coronary syndrome", "correct"),
    ("stable_angina_01", "angina", "correct"),
    ("stable_angina_01", "CAD", "correct"),
    ("stable_angina_01", "ischemic heart disease", "correct"),
    ("stable_angina_01", "Unstable angina", "partial"),
    ("stable_angina_01", "heart attack", "partial"),
    ("stable_angina_01", "something with the heart", "partial"),
    ("stable_angina_01", "pulled muscle", "differential"),
    ("stable_angina_01", "heartburn", "differential"),
    ("stable_angina_01", "stable angina or reflux", "hedged"),
    ("stable_angina_01", "appendicitis", "wrong"),
    ("migraine_01", "Migraine without aura", "correct"),
    ("migraine_01", "migraine", "correct"),
    ("migraine_01", "migraine with aura", "partial"),
    ("migraine_01", "tension-type headache", "differential"),
    ("type2_diabetes_01", "Type 2 diabetes mellitus", "correct"),
    ("type2_diabetes_01", "T2DM", "correct"),
    ("type2_diabetes_01", "diabetes type II", "correct"),
    ("type2_diabetes_01", "diabetes", "partial"),
    ("type2_diabetes_01", "type 1 diabetes", "partial"),
    ("type2_diabetes_01", "diabetes insipidus", "differential"),
])
def test_answers_are_graded_against_the_key(case_id, answer, verdict):
    result = grade_diagnosis(CASES[case_id], answer)
    assert result.verdict == verdict
    assert result.feedback and result.expected == CASES[case_id].working_diagnosis


def test_scores_reflect_how_close_the_answer_is():
    case = CASES["type2_diabetes_01"]
    scores = [grade_diagnosis(case, a).score for a in ("type 2 diabetes", "diabetes", "type 1 diabetes", "UTI", "flu")]
    assert scores == sorted(scores, reverse=True) and scores[0] == 100 and scores[-1] == 0


def test_missing_diagnosis():
    result = grade_diagnosis(CASES["migraine_01"], "   ")
    assert result.verdict == "missing" and result.score == 0 and result.submitted is None


def test_outcome_needs_correct_diagnosis_and_a_patient_who_stayed():
    case = CASES["stable_angina_01"]
    correct, partial, wrong = (grade_diagnosis(case, a) for a in ("stable angina", "unstable angina", "flu"))
    assert decide_outcome(60, correct, walked_out=False).status == "success"
    guessed = decide_outcome(30, correct, walked_out=False)  # right answer, thin history
    assert guessed.status == "partial" and "too thin" in guessed.reason
    assert decide_outcome(60, partial, walked_out=False).status == "partial"
    assert decide_outcome(90, wrong, walked_out=False).status == "failed"
    assert decide_outcome(90, correct, walked_out=True).status == "failed"
    final = decide_outcome(60, correct, walked_out=False)
    assert final.final_total == round(0.7 * 60 + 0.3 * 100)


def test_finish_with_diagnosis_drives_the_debrief(client):
    session = client.post("/api/sessions", json={"case_id": "stable_angina_01", "persona_id": "downplayer"}).json()
    branch = session["branches"][0]["id"]
    client.post(f"/api/branches/{branch}/messages", json={"text": "Hello, what brings you in?"})
    before = client.get(f"/api/branches/{branch}/debrief").json()
    assert before["result"] is None and before["diagnosis"] is None  # still in progress

    done = client.post(f"/api/branches/{branch}/finish", json={"diagnosis": "  Stable angina  "}).json()
    assert done["finished"] is True and done["diagnosis"] == "Stable angina"
    debrief = client.get(f"/api/branches/{branch}/debrief").json()
    assert debrief["diagnosis"]["verdict"] == "correct"
    assert debrief["result"]["status"] == "partial"  # correct, but one greeting is not a history
    assert debrief["summary"].startswith("You diagnosed: Stable angina.")
    assert debrief["result"]["final_total"] == round(0.7 * debrief["total"] + 30)

    # Seeing the answer and finishing again cannot change the submitted diagnosis.
    client.post(f"/api/branches/{branch}/finish", json={"diagnosis": "something else"})
    assert client.get(f"/api/branches/{branch}").json()["diagnosis"] == "Stable angina"


def test_finish_without_diagnosis_fails_and_long_answers_are_rejected(client):
    session = client.post("/api/sessions", json={"case_id": "migraine_01", "persona_id": "anxious"}).json()
    branch = session["branches"][0]["id"]
    assert client.post(f"/api/branches/{branch}/finish", json={"diagnosis": "x" * 201}).status_code == 422
    client.post(f"/api/branches/{branch}/finish", json={"diagnosis": "   "})
    debrief = client.get(f"/api/branches/{branch}/debrief").json()
    assert debrief["diagnosis"]["verdict"] == "missing" and debrief["result"]["status"] == "failed"
