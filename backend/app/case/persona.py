"""Persona archetypes: personality, trust/rapport traits, sensitivity to communication."""

from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class Level(str, Enum):
    """Disclosure threshold of a fact (see docs/design.md §3)."""

    L0 = "L0"
    L1 = "L1"
    L2 = "L2"
    L3 = "L3"


# Communication signals detected per student utterance (classifier) or by the program.
SIGNALS: tuple[str, ...] = (
    "introduction",
    "empathy",
    "open_question",
    "summary",
    "explanation",
    "jargon",
    "judgemental",
    "leading",
    "stacked",
    "dismissive",
    "inappropriate",  # sexual, insulting, harassing or abusive remarks
    "unprofessional",  # crossing a professional boundary: asking for money or personal favours
    "irrelevant",  # off-topic or absurd remarks unrelated to the consultation
    "repeat",  # computed by the program: re-asking something already answered
)

# Default (trust_delta, rapport_delta) per signal; personas override selectively.
BASE_SIGNAL_WEIGHTS: dict[str, tuple[int, int]] = {
    "introduction": (3, 5),
    "empathy": (6, 6),
    "open_question": (1, 2),
    "summary": (4, 3),
    "explanation": (4, 2),
    "jargon": (-4, -3),
    "judgemental": (-8, -8),
    "leading": (-3, -2),
    "stacked": (-2, -3),
    "dismissive": (-8, -6),
    "inappropriate": (-15, -20),
    "unprofessional": (-10, -8),  # the patient starts doubting the student is a real doctor
    "irrelevant": (0, 0),  # neutral: the patient is puzzled, the relationship does not move
    "repeat": (-2, -4),
}

# Positive signals stop paying off after this many occurrences in a branch.
SIGNAL_CAPS: dict[str, int] = {
    "introduction": 1,
    "empathy": 4,
    "summary": 3,
    "explanation": 4,
    "open_question": 8,
}


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Fact(_Frozen):
    id: str
    topic: str
    level: Level
    statement: str
    lay: str
    requires: tuple[str, ...] = ()
    weight: int = Field(default=1, ge=1, le=3)  # importance for the history score


class Persona(_Frozen):
    id: str
    label: str
    summary: str
    style: tuple[str, ...]
    deflection: str
    vague_reply: str = "Nothing special, really."
    # Spoken when trust/rapport fall below the walk-out threshold (ends the consultation).
    walkout_line: str = "I'm sorry, I don't think this is helping. I'd like to leave now."
    # Relationship traits (0-100 scale).
    initial_trust: tuple[int, int] = (50, 60)
    initial_rapport: tuple[int, int] = (50, 60)
    trust_threshold: int = Field(default=60, ge=0, le=100)  # L3 facts need trust >= this
    sensitive_groups: tuple[str, ...] = ()  # L2 facts here need trust >= sensitive_threshold
    sensitive_threshold: int = Field(default=55, ge=0, le=100)
    signal_weights: dict[str, tuple[int, int]] = Field(default_factory=dict)
    # Case-specific adjustments (merged in from the case file).
    level_overrides: dict[str, Level] = Field(default_factory=dict)
    volunteer_triggers: dict[str, tuple[str, ...]] = Field(default_factory=dict)
    lay_overrides: dict[str, str] = Field(default_factory=dict)

    @field_validator("initial_trust", "initial_rapport")
    @classmethod
    def _valid_range(cls, v: tuple[int, int]) -> tuple[int, int]:
        low, high = v
        if not 0 <= low <= high <= 100:
            raise ValueError("range must satisfy 0 <= low <= high <= 100")
        return v

    @model_validator(mode="after")
    def _known_signals(self) -> "Persona":
        unknown = set(self.signal_weights) - set(SIGNALS)
        if unknown:
            raise ValueError(f"persona '{self.id}' uses unknown signals: {sorted(unknown)}")
        return self

    def level_of(self, fact: Fact) -> Level:
        return self.level_overrides.get(fact.id, fact.level)

    def lay_of(self, fact: Fact) -> str:
        return self.lay_overrides.get(fact.id, fact.lay)

    def weight_of(self, signal: str) -> tuple[int, int]:
        return self.signal_weights.get(signal, BASE_SIGNAL_WEIGHTS[signal])


class PersonaOverride(_Frozen):
    """Case-specific adjustments of one archetype."""

    level_overrides: dict[str, Level] = Field(default_factory=dict)
    volunteer_triggers: dict[str, tuple[str, ...]] = Field(default_factory=dict)
    lay_overrides: dict[str, str] = Field(default_factory=dict)
    vague_reply: str | None = None


def apply_override(persona: Persona, override: PersonaOverride | None) -> Persona:
    if override is None:
        return persona
    update: dict[str, object] = {
        "level_overrides": override.level_overrides,
        "volunteer_triggers": override.volunteer_triggers,
        "lay_overrides": override.lay_overrides,
    }
    if override.vague_reply:
        update["vague_reply"] = override.vague_reply
    return persona.model_copy(update=update)
