"""HTTP routes."""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status

from app.analysis.compare import Comparison, compare_branches
from app.analysis.debrief import Debrief, build_debrief
from app.analysis.diagnosis import needs_semantic
from app.analysis.semantic_diagnosis import DiagnosisJudge, SemanticJudgement
from app.engine.emotion import patient_emotion
from app.engine.ports import GenerationContext, LLMError
from app.engine.types import RelationshipUpdate
from app.llm.diagnosis_judge import OverlapDiagnosisJudge
from app.analysis.history import StructuredHistory, structured_history
from app.analysis.score_tree import ScoreTree, build_score_tree
from app.analysis.scoring import ScoreCard, score_branch
from app.api import schemas
from app.case.models import Case, Persona
from app.engine.draw import DrawError, DrawOverrides, draw_session
from app.engine.pipeline import PipelineComponents, PipelineConfig, run_turn
from app.storage.repository import BranchRecord, InvalidForkError, NotFoundError, Repository
from app.voice import OpenAIVoice


logger = logging.getLogger("moodpatient")
voice_logger = logging.getLogger("uvicorn.error.moodpatient.voice")


@dataclass
class AppContainer:
    cases: dict[str, Case]
    repo: Repository
    components: PipelineComponents
    config: PipelineConfig
    llm_mode: str
    dev_mode_allowed: bool = True
    voice: OpenAIVoice | None = None
    judge: DiagnosisJudge = field(default_factory=OverlapDiagnosisJudge)
    # Admin case uploads: validated against the persona library, kept in memory only.
    persona_library: tuple[Persona, ...] = ()
    cases_dir: Path | None = None
    uploaded_case_ids: frozenset[str] = frozenset()
    _locks: dict[str, asyncio.Lock] = field(default_factory=dict)
    _prepared_speech: dict[str, tuple[asyncio.Task[bytes | None], asyncio.TimerHandle]] = field(default_factory=dict)

    def take_prepared_speech(self, exchange_id: str) -> asyncio.Task[bytes | None] | None:
        item = self._prepared_speech.pop(exchange_id, None)
        if item is None:
            return None
        task, expiry = item
        expiry.cancel()
        return task

    def _discard_prepared_speech(self, exchange_id: str) -> None:
        task = self.take_prepared_speech(exchange_id)
        if task is not None:
            task.cancel()

    def store_prepared_speech(self, exchange_id: str, task: asyncio.Task[bytes | None]) -> None:
        if len(self._prepared_speech) >= 16:
            self._discard_prepared_speech(next(iter(self._prepared_speech)))
        expiry = asyncio.get_running_loop().call_later(90, self._discard_prepared_speech, exchange_id)
        self._prepared_speech[exchange_id] = task, expiry

    async def close_prepared_speech(self) -> None:
        tasks = [task for task, _ in self._prepared_speech.values()]
        for exchange_id in tuple(self._prepared_speech):
            self._discard_prepared_speech(exchange_id)
        await asyncio.gather(*tasks, return_exceptions=True)

    def add_uploaded_case(self, case: Case) -> None:
        """Register an admin-uploaded case until the server restarts."""
        self.cases = {**self.cases, case.id: case}
        self.uploaded_case_ids = self.uploaded_case_ids | {case.id}

    def lock_for(self, branch_id: str) -> asyncio.Lock:
        return self._locks.setdefault(branch_id, asyncio.Lock())

    def case(self, case_id: str) -> Case:
        if case_id not in self.cases:
            raise NotFoundError(f"Case '{case_id}' not found")
        return self.cases[case_id]


def get_container(request: Request) -> AppContainer:
    return request.app.state.container


router = APIRouter(prefix="/api")


@router.get("/health")
def health(c: AppContainer = Depends(get_container)) -> dict[str, str | bool]:
    return {"status": "ok", "llm_mode": c.llm_mode, "dev_mode_allowed": c.dev_mode_allowed}


@router.get("/cases", response_model=list[schemas.CaseView])
def list_cases(c: AppContainer = Depends(get_container)) -> list[schemas.CaseView]:
    return [schemas.case_view(case) for case in c.cases.values()]


@router.post("/sessions", response_model=schemas.SessionView, status_code=status.HTTP_201_CREATED)
def create_session(
    body: schemas.CreateSessionRequest | None = None, c: AppContainer = Depends(get_container)
) -> schemas.SessionView:
    """Draws case, persona and initial trust/rapport at random unless overridden (dev mode)."""
    body = body or schemas.CreateSessionRequest()
    if body.has_overrides() and not c.dev_mode_allowed:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Overrides require developer mode")
    if body.case_id is not None:
        c.case(body.case_id)  # 404 for unknown case
    overrides = DrawOverrides(
        case_id=body.case_id,
        persona_id=body.persona_id,
        initial_trust=body.initial_trust,
        initial_rapport=body.initial_rapport,
        seed=body.seed,
    )
    try:
        drawn = draw_session(c.cases, overrides)
    except DrawError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc
    session, branch = c.repo.create_session(
        drawn.case_id, drawn.persona_id, (drawn.initial_trust, drawn.initial_rapport), drawn.seed
    )
    return schemas.session_view(c.case(drawn.case_id), session, (branch,))


@router.get("/sessions/{session_id}", response_model=schemas.SessionView)
def get_session(session_id: str, c: AppContainer = Depends(get_container)) -> schemas.SessionView:
    session = c.repo.get_session(session_id)
    return schemas.session_view(c.case(session.case_id), session, c.repo.list_branches(session_id))


def _branch_detail(c: AppContainer, branch: BranchRecord) -> schemas.BranchDetail:
    session = c.repo.get_session(branch.session_id)
    case = c.case(session.case_id)
    path = c.repo.get_path(branch.head_exchange_id)
    return schemas.BranchDetail(
        **schemas.branch_view(branch).model_dump(),
        exchanges=[
            schemas.exchange_view(case, session.persona_id, ex, i + 1) for i, ex in enumerate(path)
        ],
    )


@router.get("/branches/{branch_id}", response_model=schemas.BranchDetail)
def get_branch(branch_id: str, c: AppContainer = Depends(get_container)) -> schemas.BranchDetail:
    return _branch_detail(c, c.repo.get_branch(branch_id))


@router.post(
    "/branches/{branch_id}/messages",
    response_model=schemas.ExchangeView,
    status_code=status.HTTP_201_CREATED,
)
async def post_message(
    branch_id: str, body: schemas.MessageRequest, c: AppContainer = Depends(get_container)
) -> schemas.ExchangeView:
    async with c.lock_for(branch_id):
        branch = c.repo.get_branch(branch_id)
        session = c.repo.get_session(branch.session_id)
        case = c.case(session.case_id)
        persona = case.persona(session.persona_id)
        if branch.finished:
            raise HTTPException(status.HTTP_409_CONFLICT, "This consultation is finished. Retry from an earlier turn.")
        path = c.repo.get_path(branch.head_exchange_id)
        if path and path[-1].walked_out:
            raise HTTPException(status.HTTP_409_CONFLICT, "The patient has left. Retry from an earlier turn.")
        if path and path[-1].playback != "full":
            raise HTTPException(status.HTTP_409_CONFLICT, "Finish listening to or reveal the previous answer first")
        prepared: asyncio.Task[bytes | None] | None = None
        voice = c.voice if body.await_playback else None

        def preview_candidate(ctx: GenerationContext, relationship: RelationshipUpdate, text: str):
            nonlocal prepared
            assert voice is not None
            emotion = patient_emotion(persona.id, ctx.trust, ctx.rapport, relationship)

            async def synthesize() -> bytes | None:
                try:
                    return await voice.speak(
                        text, persona, ctx.trust, ctx.rapport, case.patient.sex, case.patient.age,
                        emotion=emotion, warmup_id=body.warmup_id,
                    )
                except Exception:
                    voice_logger.info("voice_parallel synthesis unavailable; using normal speech request")
                    return None

            task = asyncio.create_task(synthesize())
            prepared = task

            def discard() -> None:
                nonlocal prepared
                task.cancel()
                prepared = None

            return discard

        try:
            outcome = await run_turn(
                case, persona, path, body.text, c.components, c.config, initial=session.initial,
                preview_candidate=preview_candidate if voice is not None else None,
            )
            record = c.repo.append_exchange(branch, body.text, outcome, depth=len(path),
                                            playback="partial" if body.await_playback else "full")
        except BaseException:
            if prepared is not None:
                prepared.cancel()
            raise
        if prepared is not None:
            c.store_prepared_speech(record.id, prepared)
    return schemas.exchange_view(case, session.persona_id, record, len(path) + 1)


@router.post("/branches/{branch_id}/finish", response_model=schemas.BranchView)
async def finish(
    branch_id: str, body: schemas.FinishRequest | None = None, c: AppContainer = Depends(get_container)
) -> schemas.BranchView:
    """End this attempt with the student's diagnosis: results unlock, no more questions."""
    diagnosis = body.diagnosis if body else None
    async with c.lock_for(branch_id):  # never in the middle of a turn
        branch = c.repo.get_branch(branch_id)
        judgement = None
        if not branch.finished:
            case = c.case(c.repo.get_session(branch.session_id).case_id)
            judgement = await _judge_once(c, case, diagnosis)
        stored = judgement.model_dump_json() if judgement else None
        return schemas.branch_view(c.repo.finish_branch(branch_id, diagnosis, stored))


async def _judge_once(c: AppContainer, case: Case, diagnosis: str | None) -> SemanticJudgement | None:
    """Semantic grading when the answer key cannot decide; a failure falls back to the key."""
    if not needs_semantic(case, diagnosis):
        return None
    try:
        return await c.judge.judge(case, diagnosis or "")
    except LLMError as exc:
        logger.warning("Semantic diagnosis grading failed, using the answer key: %s", exc)
        return None


@router.post(
    "/sessions/{session_id}/fork",
    response_model=schemas.BranchView,
    status_code=status.HTTP_201_CREATED,
)
def fork(
    session_id: str, body: schemas.ForkRequest, c: AppContainer = Depends(get_container)
) -> schemas.BranchView:
    c.repo.get_session(session_id)
    exchange = c.repo.get_exchange(body.exchange_id)
    name = body.name or f"Retry from turn {exchange.depth + 1}"
    branch = c.repo.fork_branch(session_id, body.exchange_id, name)
    return schemas.branch_view(branch)


@router.get("/sessions/{session_id}/compare", response_model=Comparison)
def compare(
    session_id: str,
    a: str = Query(min_length=1, max_length=64),
    b: str = Query(min_length=1, max_length=64),
    c: AppContainer = Depends(get_container),
) -> Comparison:
    session = c.repo.get_session(session_id)
    branch_a, branch_b = c.repo.get_branch(a), c.repo.get_branch(b)
    if branch_a.session_id != session_id or branch_b.session_id != session_id:
        raise InvalidForkError("Both branches must belong to this session")
    return compare_branches(
        c.case(session.case_id),
        (branch_a.id, branch_a.name, c.repo.get_path(branch_a.head_exchange_id)),
        (branch_b.id, branch_b.name, c.repo.get_path(branch_b.head_exchange_id)),
    )


@router.get("/sessions/{session_id}/score-tree", response_model=ScoreTree)
def score_tree(session_id: str, c: AppContainer = Depends(get_container)) -> ScoreTree:
    """Per-turn score history of every branch; the original branch is the official attempt."""
    session = c.repo.get_session(session_id)
    branches = [
        (b.id, b.name, b.forked_from_exchange_id, c.repo.get_path(b.head_exchange_id))
        for b in c.repo.list_branches(session_id)
    ]
    return build_score_tree(c.case(session.case_id), session.initial, branches)


@router.get("/branches/{branch_id}/score", response_model=ScoreCard)
def score(branch_id: str, c: AppContainer = Depends(get_container)) -> ScoreCard:
    branch = c.repo.get_branch(branch_id)
    session = c.repo.get_session(branch.session_id)
    path = c.repo.get_path(branch.head_exchange_id)
    return score_branch(c.case(session.case_id), path, session.initial)


@router.get("/branches/{branch_id}/debrief", response_model=Debrief)
def debrief(branch_id: str, c: AppContainer = Depends(get_container)) -> Debrief:
    """Teaching feedback: strengths, improvements with tips, open topics, per-turn notes."""
    branch = c.repo.get_branch(branch_id)
    session = c.repo.get_session(branch.session_id)
    case = c.case(session.case_id)
    path = c.repo.get_path(branch.head_exchange_id)
    semantic = (SemanticJudgement.model_validate_json(branch.diagnosis_judgement)
                if branch.diagnosis_judgement else None)
    return build_debrief(case, case.persona(session.persona_id), path, session.initial,
                         finished=branch.finished, diagnosis=branch.diagnosis, semantic=semantic)


@router.get("/branches/{branch_id}/history", response_model=StructuredHistory)
def history(
    branch_id: str, reveal: bool = False, c: AppContainer = Depends(get_container)
) -> StructuredHistory:
    branch = c.repo.get_branch(branch_id)
    session = c.repo.get_session(branch.session_id)
    path = c.repo.get_path(branch.head_exchange_id)
    return structured_history(c.case(session.case_id), path, reveal=reveal)
