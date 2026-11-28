from __future__ import annotations

import itertools
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.case.loader import load_case, load_persona_library
from app.case.models import Case, Persona
from app.config import BACKEND_DIR, ProviderConfig, Settings
from app.engine.types import Classification, Disclosure, ExchangeRecord
from app.main import create_app

CASE_FILE = BACKEND_DIR / "data" / "cases" / "stable_angina.yaml"
PERSONA_FILE = BACKEND_DIR / "data" / "personas.yaml"
_ids = itertools.count(1)


@pytest.fixture(scope="session")
def library():
    return load_persona_library(PERSONA_FILE)


@pytest.fixture(scope="session")
def case(library) -> Case:
    return load_case(CASE_FILE, library)


@pytest.fixture
def downplayer(case: Case) -> Persona:
    return case.persona("downplayer")


@pytest.fixture
def anxious(case: Case) -> Persona:
    return case.persona("anxious")


def make_exchange(
    *,
    topics: tuple[str, ...] = (),
    said: tuple[str, ...] = (),
    empathy: bool = False,
    playback: str = "full",
    parent_id: str | None = None,
    student: str = "q",
    patient: str = "a",
) -> ExchangeRecord:
    n = next(_ids)
    return ExchangeRecord(
        id=f"ex{n}",
        session_id="s1",
        branch_id="b1",
        parent_id=parent_id,
        depth=0,
        student_text=student,
        patient_text=patient,
        classification=Classification(topics=topics, empathy=empathy),
        disclosure=Disclosure(allowed_new=said),
        said_fact_ids=said,
        attempts=(),
        fallback_used=False,
        playback=playback,  # type: ignore[arg-type]
        timings_ms={},
        created_at="2026-11-28T00:00:00",
    )


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(
        llm_mode="mock",
        provider=ProviderConfig(None, None, "json_schema", "m", "m", "m"),
        db_path=tmp_path / "test.db",
        cases_dir=CASE_FILE.parent,
        history_turns=6,
        cors_origins=("http://localhost:5173",),
        persona_file=PERSONA_FILE,
    )


@pytest.fixture
def client(settings: Settings) -> TestClient:
    return TestClient(create_app(settings))
