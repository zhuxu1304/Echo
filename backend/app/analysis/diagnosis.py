"""Grades the student's final diagnosis and decides whether the consultation succeeded.

First the answer key (deterministic keyword rules). If no rule matches, or the
answer is negated ("not angina"), a stored semantic judgement gives a relative
score instead (see semantic_diagnosis.py).
"""

from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, ConfigDict

from app.analysis.semantic_diagnosis import SemanticJudgement, is_negated
from app.case.diagnosis_key import DiagnosisRule
from app.case.models import Case

Verdict = Literal["correct", "partial", "differential", "hedged", "wrong", "missing"]
Status = Literal["success", "partial", "failed"]

DEFAULT_SCORES: dict[str, int] = {"correct": 100, "partial": 50, "differential": 15, "hedged": 50}
# Final score: the conversation (history + communication) and the diagnosis both count.
PROCESS_WEIGHT = 0.7
DIAGNOSIS_WEIGHT = 0.3
# A correct diagnosis only wins with a history that supports it, so guessing early does not pay.
PROCESS_PASS = 50


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True)


class DiagnosisResult(_Frozen):
    submitted: str | None
    verdict: Verdict
    score: int  # 0-100
    matched: str = ""  # label of the recognised diagnosis
    feedback: str
    expected: str  # the case's working diagnosis
    method: Literal["key", "semantic"] = "key"  # answer key, or relative score from the semantic judge


class Outcome(_Frozen):
    status: Status
    reason: str
    final_total: int  # 0-100: weighted process + diagnosis
    process_total: int
    diagnosis_score: int


def _normalise(text: str) -> str:
    return " ".join(re.sub(r"[^a-z0-9]+", " ", text.casefold()).split())


def _has(text: str, term: str) -> bool:
    return re.search(rf"(?<![a-z0-9]){re.escape(_normalise(term))}", text) is not None


def _matches(text: str, rule: DiagnosisRule) -> bool:
    return all(_has(text, t) for t in rule.all) and not any(_has(text, t) for t in rule.none)


def _first(text: str, rules: tuple[DiagnosisRule, ...]) -> DiagnosisRule | None:
    return next((r for r in rules if _matches(text, r)), None)


def needs_semantic(case: Case, submitted: str | None) -> bool:
    """Ask the semantic judge only when the answer key cannot grade the answer reliably."""
    if not submitted or not submitted.strip():
        return False
    return is_negated(submitted) or _grade_by_key(case, submitted).verdict == "wrong"


def grade_diagnosis(
    case: Case, submitted: str | None, semantic: SemanticJudgement | None = None
) -> DiagnosisResult:
    key_result = _grade_by_key(case, submitted)
    if semantic is not None and key_result.verdict != "missing" and needs_semantic(case, submitted):
        return DiagnosisResult(
            submitted=submitted, verdict=semantic.verdict, score=semantic.score, matched=semantic.matched,
            feedback=semantic.feedback, expected=case.working_diagnosis, method="semantic",
        )
    return key_result


def _grade_by_key(case: Case, submitted: str | None) -> DiagnosisResult:
    expected = case.working_diagnosis
    text = _normalise(submitted or "")
    if not text:
        return DiagnosisResult(submitted=None, verdict="missing", score=0, expected=expected,
                               feedback="No diagnosis was submitted. Finish by committing to a working diagnosis.")
    key = case.diagnosis_key
    accepted, partial, differential = _first(text, key.accepted), _first(text, key.partial), _first(text, key.differentials)
    if accepted and differential:
        # Listing several conditions is a differential, not a working diagnosis.
        return DiagnosisResult(
            submitted=submitted, verdict="hedged", score=DEFAULT_SCORES["hedged"], matched=accepted.label,
            expected=expected, feedback=f"You named the right diagnosis ({accepted.label}) but also "
            f"{differential.label}. Commit to one working diagnosis and say why the others are less likely.")
    for verdict, rule in (("correct", accepted), ("partial", partial), ("differential", differential)):
        if rule is not None:
            default = {"correct": "Correct.", "partial": "Partly right.", "differential": "Plausible, but not this patient."}
            return DiagnosisResult(submitted=submitted, verdict=verdict, matched=rule.label, expected=expected,
                                   score=rule.score if rule.score is not None else DEFAULT_SCORES[verdict],
                                   feedback=rule.feedback or default[verdict])
    return DiagnosisResult(submitted=submitted, verdict="wrong", score=0, expected=expected,
                           feedback="This diagnosis does not fit the history. Compare it with the key findings below.")


def decide_outcome(process_total: int, diagnosis: DiagnosisResult, walked_out: bool) -> Outcome:
    final = round(PROCESS_WEIGHT * process_total + DIAGNOSIS_WEIGHT * diagnosis.score)

    def outcome(status: Status, reason: str) -> Outcome:
        return Outcome(status=status, reason=reason, final_total=final,
                       process_total=process_total, diagnosis_score=diagnosis.score)

    if walked_out:
        return outcome("failed", "The patient walked out before the consultation was complete.")
    if diagnosis.verdict == "correct" and process_total >= PROCESS_PASS:
        return outcome("success", "You reached the correct working diagnosis with a solid history.")
    if diagnosis.verdict == "correct":
        return outcome("partial", f"Correct diagnosis, but the history was too thin to support it "
                                  f"(conversation {process_total}/100, {PROCESS_PASS} needed).")
    if diagnosis.verdict in ("partial", "hedged") or diagnosis.score >= 50:
        return outcome("partial", "Your diagnosis points in the right direction but is not precise enough.")
    if diagnosis.verdict == "missing":
        return outcome("failed", "No diagnosis was submitted.")
    return outcome("failed", "The diagnosis does not match this patient's condition.")
