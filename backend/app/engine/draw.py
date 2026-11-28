"""Random session setup: case x persona x initial trust/rapport (reproducible by seed)."""

from __future__ import annotations

import random
import secrets
from dataclasses import dataclass

from app.case.models import Case


@dataclass(frozen=True)
class DrawOverrides:
    """Developer-mode overrides; None means 'draw at random'."""

    case_id: str | None = None
    persona_id: str | None = None
    initial_trust: int | None = None
    initial_rapport: int | None = None
    seed: int | None = None


@dataclass(frozen=True)
class SessionDraw:
    case_id: str
    persona_id: str
    initial_trust: int
    initial_rapport: int
    seed: int


class DrawError(ValueError):
    pass


def draw_session(cases: dict[str, Case], overrides: DrawOverrides = DrawOverrides()) -> SessionDraw:
    if not cases:
        raise DrawError("No cases available")
    seed = overrides.seed if overrides.seed is not None else secrets.randbelow(2**31)
    rng = random.Random(seed)

    case_id = overrides.case_id or rng.choice(sorted(cases))
    if case_id not in cases:
        raise DrawError(f"Unknown case '{case_id}'")
    case = cases[case_id]

    persona_ids = sorted(p.id for p in case.personas)
    persona_id = overrides.persona_id or rng.choice(persona_ids)
    if persona_id not in persona_ids:
        raise DrawError(f"Unknown persona '{persona_id}'")
    persona = case.persona(persona_id)

    trust = overrides.initial_trust
    if trust is None:
        trust = rng.randint(*persona.initial_trust)
    rapport = overrides.initial_rapport
    if rapport is None:
        rapport = rng.randint(*persona.initial_rapport)
    return SessionDraw(case_id, persona_id, trust, rapport, seed)
