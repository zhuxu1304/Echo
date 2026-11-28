"""Immutable domain models for a patient case, loaded from YAML."""

from __future__ import annotations

from functools import cached_property

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.case.persona import Fact, Level, Persona  # noqa: F401  (re-exported)
from app.case.diagnosis_key import DiagnosisKey

# Special intent topics that are not part of a case's topic catalogue.
OPEN = "open"
SMALLTALK = "smalltalk"
UNLISTED = "unlisted"
SPECIAL_TOPICS: tuple[str, ...] = (OPEN, SMALLTALK, UNLISTED)


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Subtopic(_Frozen):
    id: str
    label: str
    description: str
    keywords: tuple[str, ...] = ()


class TopicGroup(_Frozen):
    id: str
    label: str
    section: str
    description: str
    keywords: tuple[str, ...] = ()
    subtopics: tuple[Subtopic, ...]


class PatientProfile(_Frozen):
    name: str
    age: int = Field(ge=0, le=120)
    sex: str
    setting: str
    # Optional avatar name (a GLB in frontend/public/avatars, without "-facebuilder.glb").
    # Omitted: the frontend picks a stock avatar from sex and age.
    avatar: str | None = Field(default=None, pattern=r"^[a-z0-9][a-z0-9-]{0,39}$")


class Case(BaseModel):
    """A fictional patient case. Treated as immutable after loading."""

    model_config = ConfigDict(frozen=True, extra="forbid", ignored_types=(cached_property,))

    id: str
    title: str
    summary: str
    working_diagnosis: str
    diagnosis_key: DiagnosisKey  # how the student's final diagnosis is graded
    # Topic group of the chief complaint: open follow-ups ('Tell me more') target it.
    presenting_group: str | None = None
    evidence: tuple[str, ...]
    patient: PatientProfile
    sections: tuple[str, ...]
    topics: tuple[TopicGroup, ...]
    facts: tuple[Fact, ...]
    personas: tuple[Persona, ...]

    # ---- lookups -------------------------------------------------------

    @cached_property
    def _facts_by_id(self) -> dict[str, Fact]:
        return {f.id: f for f in self.facts}

    @cached_property
    def _groups_by_id(self) -> dict[str, TopicGroup]:
        return {g.id: g for g in self.topics}

    @cached_property
    def _subtopic_group(self) -> dict[str, TopicGroup]:
        return {s.id: g for g in self.topics for s in g.subtopics}

    @cached_property
    def _subtopics_by_id(self) -> dict[str, Subtopic]:
        return {s.id: s for g in self.topics for s in g.subtopics}

    def fact(self, fact_id: str) -> Fact:
        return self._facts_by_id[fact_id]

    def has_fact(self, fact_id: str) -> bool:
        return fact_id in self._facts_by_id

    def persona(self, persona_id: str) -> Persona:
        for p in self.personas:
            if p.id == persona_id:
                return p
        raise KeyError(f"Unknown persona '{persona_id}' for case '{self.id}'")

    def is_group(self, topic_id: str) -> bool:
        return topic_id in self._groups_by_id

    def is_subtopic(self, topic_id: str) -> bool:
        return topic_id in self._subtopic_group

    def group(self, group_id: str) -> TopicGroup:
        return self._groups_by_id[group_id]

    def group_of(self, topic_id: str) -> TopicGroup:
        """Group of a subtopic id, or the group itself for a group id."""
        if self.is_group(topic_id):
            return self._groups_by_id[topic_id]
        return self._subtopic_group[topic_id]

    def subtopic(self, topic_id: str) -> Subtopic:
        return self._subtopics_by_id[topic_id]

    def topic_label(self, topic_id: str) -> str:
        if self.is_group(topic_id):
            return self._groups_by_id[topic_id].label
        if self.is_subtopic(topic_id):
            group = self._subtopic_group[topic_id]
            return f"{group.label}: {self._subtopics_by_id[topic_id].label}"
        return topic_id

    def all_topic_ids(self) -> tuple[str, ...]:
        ids: list[str] = list(SPECIAL_TOPICS)
        for g in self.topics:
            ids.append(g.id)
            ids.extend(s.id for s in g.subtopics)
        return tuple(ids)

    def facts_in_group(self, group_id: str) -> tuple[Fact, ...]:
        return tuple(f for f in self.facts if self._subtopic_group[f.topic].id == group_id)

    def facts_on_topic(self, topic_id: str) -> tuple[Fact, ...]:
        return tuple(f for f in self.facts if f.topic == topic_id)

    # ---- validation ----------------------------------------------------

    @model_validator(mode="after")
    def _check_references(self) -> "Case":
        errors = _reference_errors(self)
        if errors:
            raise ValueError("Invalid case definition:\n- " + "\n- ".join(errors))
        return self


def _duplicates(ids: list[str]) -> set[str]:
    seen: set[str] = set()
    return {i for i in ids if i in seen or seen.add(i)}  # type: ignore[func-returns-value]


def _reference_errors(case: Case) -> list[str]:
    errors: list[str] = []
    group_ids = [g.id for g in case.topics]
    subtopic_ids = [s.id for g in case.topics for s in g.subtopics]
    fact_ids = [f.id for f in case.facts]

    for dup in _duplicates(group_ids + subtopic_ids + list(SPECIAL_TOPICS)):
        errors.append(f"duplicate topic id '{dup}'")
    for dup in _duplicates(fact_ids):
        errors.append(f"duplicate fact id '{dup}'")
    for dup in _duplicates([p.id for p in case.personas]):
        errors.append(f"duplicate persona id '{dup}'")

    known_subtopics, known_facts, known_groups = set(subtopic_ids), set(fact_ids), set(group_ids)
    if case.presenting_group is not None and case.presenting_group not in known_groups:
        errors.append(f"presenting_group '{case.presenting_group}' is not a topic group")
    for g in case.topics:
        if g.section not in case.sections:
            errors.append(f"group '{g.id}' uses unknown section '{g.section}'")
        for s in g.subtopics:
            if not s.id.startswith(f"{g.id}."):
                errors.append(f"subtopic '{s.id}' must be prefixed with '{g.id}.'")
    for f in case.facts:
        if f.topic not in known_subtopics:
            errors.append(f"fact '{f.id}' references unknown subtopic '{f.topic}'")
        errors.extend(
            f"fact '{f.id}' requires unknown fact '{r}'" for r in f.requires if r not in known_facts
        )
    for p in case.personas:
        errors.extend(
            f"persona '{p.id}' overrides unknown fact '{fid}'"
            for fid in p.level_overrides
            if fid not in known_facts
        )
        errors.extend(
            f"persona '{p.id}' rephrases unknown fact '{fid}'"
            for fid in p.lay_overrides
            if fid not in known_facts
        )
        for fid, groups in p.volunteer_triggers.items():
            if fid not in known_facts:
                errors.append(f"persona '{p.id}' volunteers unknown fact '{fid}'")
            errors.extend(
                f"persona '{p.id}' trigger uses unknown group '{grp}'"
                for grp in groups
                if grp not in known_groups
            )
    return errors
