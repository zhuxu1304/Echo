"""Admin case upload: validate, preview, add for this run, and the dev-mode gate."""

from __future__ import annotations

from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from app.case.loader import CaseLoadError, load_persona_library, parse_case_text
from app.main import create_app
from tests.conftest import CASE_FILE, PERSONA_FILE

SOURCE = CASE_FILE.read_text(encoding="utf-8")
NEW_ID = "uploaded_angina_01"


def _renamed(text: str = SOURCE, case_id: str = NEW_ID) -> str:
    return text.replace("id: stable_angina_01", f"id: {case_id}", 1)


def test_parse_case_text_accepts_a_valid_case():
    case = parse_case_text(_renamed(), load_persona_library(PERSONA_FILE))
    assert case.id == NEW_ID
    assert case.patient.avatar == "peter"


@pytest.mark.parametrize("text, message", [
    ("just a string", "mapping at top level"),
    ("id: [unclosed", "Cannot parse"),
    ("personas: []\n", "persona_overrides"),
])
def test_parse_case_text_rejects_bad_input(text, message):
    with pytest.raises(CaseLoadError, match=message):
        parse_case_text(text, load_persona_library(PERSONA_FILE))


def test_dry_run_previews_without_adding(client):
    res = client.post("/api/dev/cases", json={"content": _renamed()})
    assert res.status_code == 200
    body = res.json()
    assert body["id"] == NEW_ID and body["added"] is False
    assert body["facts"] > 0 and body["patient_avatar"] == "peter"
    assert NEW_ID not in {c["id"] for c in client.get("/api/cases").json()}


def test_added_case_can_be_started(client):
    res = client.post("/api/dev/cases", json={"content": _renamed(), "dry_run": False})
    assert res.status_code == 200 and res.json()["added"] is True
    assert NEW_ID in {c["id"] for c in client.get("/api/cases").json()}
    labels = {o["id"]: o["label"] for o in client.get("/api/dev/options").json()["cases"]}
    assert labels[NEW_ID].endswith("(added)")
    session = client.post("/api/sessions", json={"case_id": NEW_ID})
    assert session.status_code == 201
    assert session.json()["case_id"] == NEW_ID
    assert session.json()["patient_sex"] == "male"


def test_duplicate_id_is_rejected(client):
    res = client.post("/api/dev/cases", json={"content": SOURCE})
    assert res.status_code == 409
    assert "stable_angina_01" in res.json()["detail"]


def test_invalid_case_reports_the_field(client):
    broken = _renamed().replace("working_diagnosis:", "working_diagnosis_typo:", 1)
    res = client.post("/api/dev/cases", json={"content": broken})
    assert res.status_code == 422
    assert "working_diagnosis" in res.json()["detail"]


def test_invalid_avatar_name_is_rejected(client):
    bad = _renamed().replace("avatar: peter", "avatar: ../../etc", 1)
    res = client.post("/api/dev/cases", json={"content": bad})
    assert res.status_code == 422
    assert "avatar" in res.json()["detail"]


def test_oversized_upload_is_rejected(client):
    res = client.post("/api/dev/cases", json={"content": "x" * 600_000})
    assert res.status_code == 422  # max_length on the request model


def test_template_download(client):
    res = client.get("/api/dev/cases/template")
    assert res.status_code == 200
    assert "attachment" in res.headers["content-disposition"]
    assert res.text.startswith("# Case template")
    assert "id: migraine_01" in res.text


def test_health_reports_dev_mode(client):
    assert client.get("/api/health").json()["dev_mode_allowed"] is True


def test_upload_needs_dev_mode(settings):
    locked = TestClient(create_app(replace(settings, dev_mode_allowed=False)))
    assert locked.get("/api/health").json()["dev_mode_allowed"] is False
    assert locked.post("/api/dev/cases", json={"content": _renamed()}).status_code == 403
    assert locked.get("/api/dev/cases/template").status_code == 403
