"""Deterministic disclosure engine: which facts may the patient reveal now?

Rules (docs/design.md §3):
  L0  open question, or its group is discussed, or a persona volunteer trigger fires
  L1  its group or subtopic is asked
  L2  its subtopic is asked
  L3  its subtopic is asked AND trust >= persona.trust_threshold
L2 facts in a persona's sensitive groups also need trust >= sensitive_threshold.
Unlocking a fact also unlocks its `requires` chain. Trust is the value after
this turn's update, so an empathic remark helps the question in the same turn.
"""

from __future__ import annotations

from app.case.models import OPEN, Case, Fact, Level, Persona
from app.engine.state import BranchState
from app.engine.types import Classification, Disclosure

_GROUP_LEVELS = frozenset({Level.L0, Level.L1})
_SUBTOPIC_LEVELS = frozenset({Level.L0, Level.L1, Level.L2})


def decide(
    case: Case,
    persona: Persona,
    classification: Classification,
    state: BranchState,
    trust: int | None = None,
) -> Disclosure:
    current_trust = state.trust if trust is None else trust
    unlocked: dict[str, str] = {}
    withheld: set[str] = set()

    for topic in classification.topics:
        follow_up = state.turns > 0
        for fact_id, reason in _unlock_for_topic(
            case, persona, topic, current_trust, withheld, follow_up
        ):
            unlocked.setdefault(fact_id, reason)

    with_deps = _add_requirements(case, unlocked)
    allowed_new = tuple(
        f.id for f in case.facts if f.id in with_deps and f.id not in state.disclosed
    )
    still_withheld = tuple(
        f.id
        for f in case.facts
        if f.id in withheld and f.id not in with_deps and f.id not in state.disclosed
    )
    blocked = set(with_deps) | set(still_withheld) | state.disclosed
    deferred = tuple(
        f.id for f in _broadly_touched(case, persona, classification) if f.id not in blocked
    )
    return Disclosure(
        allowed_new=allowed_new,
        withheld=still_withheld,
        deferred=deferred,
        reasons={fid: with_deps[fid] for fid in allowed_new},
    )


def _broadly_touched(case: Case, persona: Persona, cls: Classification) -> list[Fact]:
    """Facts in a group that was asked about only broadly and that need a specific question."""
    groups = {t for t in cls.topics if case.is_group(t)}
    return [
        f
        for f in case.facts
        if case.group_of(f.topic).id in groups and persona.level_of(f) not in _GROUP_LEVELS
    ]


def _unlock_for_topic(
    case: Case,
    persona: Persona,
    topic: str,
    trust: int,
    withheld: set[str],
    follow_up: bool = False,
) -> list[tuple[str, str]]:
    if topic == OPEN:
        found = [(f.id, "open question") for f in case.facts if persona.level_of(f) is Level.L0]
        # After the opener, an open invitation ('Tell me more') is about the chief complaint.
        if follow_up and case.presenting_group:
            found += [
                (fid, "open follow-up on the presenting complaint")
                for fid, _ in _unlock_group(case, persona, case.presenting_group)
            ]
        return found
    if case.is_group(topic):
        return _unlock_group(case, persona, topic)
    if case.is_subtopic(topic):
        return _unlock_subtopic(case, persona, topic, trust, withheld)
    return []  # smalltalk / unlisted / unknown ids unlock nothing


def _unlock_group(case: Case, persona: Persona, group_id: str) -> list[tuple[str, str]]:
    found = [
        (f.id, f"asked about {group_id}")
        for f in case.facts_in_group(group_id)
        if persona.level_of(f) in _GROUP_LEVELS
    ]
    return found + _volunteered(case, persona, group_id)


def _unlock_subtopic(
    case: Case,
    persona: Persona,
    topic: str,
    trust: int,
    withheld: set[str],
) -> list[tuple[str, str]]:
    group_id = case.group_of(topic).id
    sensitive = group_id in persona.sensitive_groups
    found: list[tuple[str, str]] = []
    for fact in case.facts_on_topic(topic):
        level = persona.level_of(fact)
        if level is Level.L2 and sensitive and trust < persona.sensitive_threshold:
            withheld.add(fact.id)
        elif level in _SUBTOPIC_LEVELS:
            found.append((fact.id, f"asked specifically about {topic}"))
        elif level is Level.L3 and trust >= persona.trust_threshold:
            found.append((fact.id, f"asked about {topic} with trust {trust} >= {persona.trust_threshold}"))
        else:
            withheld.add(fact.id)
    return found + _volunteered(case, persona, group_id)


def _volunteered(case: Case, persona: Persona, group_id: str) -> list[tuple[str, str]]:
    """L0 facts of the discussed group plus persona-specific volunteer triggers."""
    found: list[tuple[str, str]] = []
    for fact_id, groups in persona.volunteer_triggers.items():
        fact: Fact = case.fact(fact_id)
        if group_id in groups and persona.level_of(fact) is Level.L0:
            found.append((fact_id, f"volunteered by persona while discussing {group_id}"))
    same_group = [
        (f.id, f"volunteered while discussing {group_id}")
        for f in case.facts_in_group(group_id)
        if persona.level_of(f) is Level.L0
    ]
    return found + same_group


def _add_requirements(case: Case, unlocked: dict[str, str]) -> dict[str, str]:
    result = dict(unlocked)
    stack = list(unlocked)
    while stack:
        fact_id = stack.pop()
        for req in case.fact(fact_id).requires:
            if req not in result:
                result[req] = f"implied by {fact_id}"
                stack.append(req)
    return result


def recap_only(disclosure: Disclosure) -> Disclosure:
    """A pure recap ('So... Have I got that right?') may confirm only facts already said.

    Facts the student merely states in a summary are not credited, so guessing
    details into a summary cannot earn history points.
    """
    return Disclosure(allowed_new=(), withheld=(), deferred=(), reasons={})
