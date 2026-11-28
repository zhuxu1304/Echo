"""Load and validate the persona library and case YAML files."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml
from pydantic import ValidationError

from app.case.models import Case
from app.case.persona import Persona, PersonaOverride, apply_override


class CaseLoadError(Exception):
    """Raised when a case or persona file cannot be read or is invalid."""


def _parse_mapping(text: str, source: str) -> dict[str, Any]:
    try:
        raw = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        raise CaseLoadError(f"Cannot parse {source}: {exc}") from exc
    if not isinstance(raw, dict):
        raise CaseLoadError(f"File {source} must contain a mapping at top level")
    return raw


def _read_mapping(path: Path) -> dict[str, Any]:
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise CaseLoadError(f"Cannot read {path}: {exc}") from exc
    return _parse_mapping(text, str(path))


def load_persona_library(path: Path) -> tuple[Persona, ...]:
    raw = _read_mapping(path)
    try:
        personas = tuple(Persona.model_validate(p) for p in raw.get("personas", []))
    except ValidationError as exc:
        raise CaseLoadError(f"Persona file {path} is invalid:\n{exc}") from exc
    if not personas:
        raise CaseLoadError(f"Persona file {path} defines no personas")
    if len({p.id for p in personas}) != len(personas):
        raise CaseLoadError(f"Duplicate persona ids in {path}")
    return personas


def _merge_personas(
    path: Path | str, raw_overrides: Any, library: tuple[Persona, ...]
) -> list[dict[str, Any]]:
    overrides = raw_overrides or {}
    if not isinstance(overrides, dict):
        raise CaseLoadError(f"persona_overrides in {path} must be a mapping")
    known = {p.id for p in library}
    unknown = set(overrides) - known
    if unknown:
        raise CaseLoadError(f"persona_overrides in {path} reference unknown personas: {sorted(unknown)}")
    try:
        parsed = {pid: PersonaOverride.model_validate(o) for pid, o in overrides.items()}
    except ValidationError as exc:
        raise CaseLoadError(f"persona_overrides in {path} are invalid:\n{exc}") from exc
    return [apply_override(p, parsed.get(p.id)).model_dump() for p in library]


def _case_from_mapping(raw: dict[str, Any], source: str, library: tuple[Persona, ...]) -> Case:
    if "personas" in raw:
        raise CaseLoadError(f"{source}: define personas in the library, use persona_overrides here")
    data = {k: v for k, v in raw.items() if k != "persona_overrides"}
    data["personas"] = _merge_personas(source, raw.get("persona_overrides"), library)
    try:
        return Case.model_validate(data)
    except ValidationError as exc:
        raise CaseLoadError(f"Case file {source} is invalid:\n{exc}") from exc


def load_case(path: Path, library: tuple[Persona, ...]) -> Case:
    return _case_from_mapping(_read_mapping(path), str(path), library)


def parse_case_text(text: str, library: tuple[Persona, ...], source: str = "upload") -> Case:
    """Validate case YAML that is not on disk (an admin upload)."""
    return _case_from_mapping(_parse_mapping(text, source), source, library)


def load_cases(directory: Path, persona_file: Path) -> dict[str, Case]:
    library = load_persona_library(persona_file)
    files = sorted(directory.glob("*.yaml"))
    if not files:
        raise CaseLoadError(f"No case files found in {directory}")
    cases = [load_case(p, library) for p in files]
    by_id = {c.id: c for c in cases}
    if len(by_id) != len(cases):
        raise CaseLoadError(f"Duplicate case ids in {directory}")
    return by_id
