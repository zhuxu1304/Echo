"""Admin case upload: validate a case YAML and add it for the current server run.

Uploaded cases live in memory only: they are not written to the cases directory
and disappear on restart. Disabled together with developer mode (DEV_MODE_ALLOWED=false).
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field

from app.api.dev_routes import require_dev
from app.api.routes import AppContainer
from app.case.loader import CaseLoadError, parse_case_text
from app.case.models import Case

admin_case_router = APIRouter(prefix="/api/dev/cases")

MAX_CASE_BYTES = 512_000
TEMPLATE_FILE = "migraine.yaml"
TEMPLATE_HEADER = """\
# Case template: a copy of a built-in case. To make your own case:
#   1. Change `id` to a new, unique value (for example my_case_01).
#   2. Rewrite title, summary, working_diagnosis, diagnosis_key, patient, topics and facts.
#   3. patient.avatar is optional: peter, sophie or angela. Leave it out to pick one from sex and age.
#   4. persona_overrides may only name personas from backend/data/personas.yaml.
# Upload it under Settings -> Admin -> Add case. It stays available until the server restarts.

"""


class CaseUploadRequest(BaseModel):
    content: str = Field(min_length=1, max_length=MAX_CASE_BYTES)
    # True: only validate and preview. False: also add the case for this server run.
    dry_run: bool = True


class CasePreview(BaseModel):
    id: str
    title: str
    summary: str
    working_diagnosis: str
    patient_name: str
    patient_age: int
    patient_sex: str
    patient_avatar: str | None
    setting: str
    sections: int
    topics: int
    facts: int
    personas: int
    added: bool


def _preview(case: Case, added: bool) -> CasePreview:
    return CasePreview(
        id=case.id,
        title=case.title,
        summary=case.summary.strip(),
        working_diagnosis=case.working_diagnosis,
        patient_name=case.patient.name,
        patient_age=case.patient.age,
        patient_sex=case.patient.sex,
        patient_avatar=case.patient.avatar,
        setting=case.patient.setting,
        sections=len(case.sections),
        topics=len(case.topics),
        facts=len(case.facts),
        personas=len(case.personas),
        added=added,
    )


@admin_case_router.get("/template", response_class=PlainTextResponse)
def case_template(c: AppContainer = Depends(require_dev)) -> PlainTextResponse:
    if c.cases_dir is None or not (c.cases_dir / TEMPLATE_FILE).is_file():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No case template is available on this server")
    try:
        body = (c.cases_dir / TEMPLATE_FILE).read_text(encoding="utf-8")
    except OSError as exc:
        raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, "Cannot read the case template") from exc
    return PlainTextResponse(
        TEMPLATE_HEADER + body,
        media_type="application/x-yaml",
        headers={"Content-Disposition": 'attachment; filename="case-template.yaml"'},
    )


@admin_case_router.post("", response_model=CasePreview)
def upload_case(body: CaseUploadRequest, c: AppContainer = Depends(require_dev)) -> CasePreview:
    if len(body.content.encode("utf-8")) > MAX_CASE_BYTES:
        raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, "Case file is larger than 500 KB")
    if not c.persona_library:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "The persona library is not loaded")
    try:
        case = parse_case_text(body.content, c.persona_library, source="the uploaded file")
    except CaseLoadError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    if case.id in c.cases:
        raise HTTPException(
            status.HTTP_409_CONFLICT, f"A case with id '{case.id}' already exists. Change `id` in the file."
        )
    if not body.dry_run:
        c.add_uploaded_case(case)
    return _preview(case, added=not body.dry_run)
