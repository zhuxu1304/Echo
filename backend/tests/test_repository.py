from __future__ import annotations

import pytest

from app.engine.types import Classification, Disclosure, TurnOutcome
from app.storage.repository import InvalidForkError, NotFoundError, Repository


def outcome(text: str, said: tuple[str, ...] = ()) -> TurnOutcome:
    return TurnOutcome(
        patient_text=text,
        classification=Classification(topics=("smalltalk",)),
        disclosure=Disclosure(allowed_new=said),
        said_fact_ids=said,
        attempts=(),
        fallback_used=False,
        timings_ms={"total": 1},
    )


@pytest.fixture
def repo(tmp_path) -> Repository:
    return Repository(tmp_path / "r.db")


def append(repo: Repository, branch_id: str, text: str, said=()):
    branch = repo.get_branch(branch_id)
    depth = len(repo.get_path(branch.head_exchange_id))
    return repo.append_exchange(branch, f"Q {text}", outcome(text, said), depth)


def test_path_follows_parents_in_order(repo):
    _, main = repo.create_session("c", "p")
    for t in ("one", "two", "three"):
        append(repo, main.id, t)
    path = repo.get_path(repo.get_branch(main.id).head_exchange_id)
    assert [e.patient_text for e in path] == ["one", "two", "three"]
    assert [e.depth for e in path] == [0, 1, 2]


def test_fork_keeps_original_and_shares_prefix(repo):
    session, main = repo.create_session("c", "p")
    first = append(repo, main.id, "one")
    append(repo, main.id, "two")
    fork = repo.fork_branch(session.id, first.id, "retry")
    append(repo, fork.id, "two-b")

    original = repo.get_path(repo.get_branch(main.id).head_exchange_id)
    forked = repo.get_path(repo.get_branch(fork.id).head_exchange_id)
    assert [e.patient_text for e in original] == ["one", "two"]
    assert [e.patient_text for e in forked] == ["one", "two-b"]
    assert len(repo.list_branches(session.id)) == 2


def test_fork_rejects_foreign_exchange(repo):
    s1, b1 = repo.create_session("c", "p")
    s2, _ = repo.create_session("c", "p")
    ex = append(repo, b1.id, "one")
    with pytest.raises(InvalidForkError):
        repo.fork_branch(s2.id, ex.id, "x")


def test_stale_head_is_rejected(repo):
    _, main = repo.create_session("c", "p")
    stale = repo.get_branch(main.id)
    append(repo, main.id, "one")
    with pytest.raises(InvalidForkError):
        repo.append_exchange(stale, "Q", outcome("late"), 0)


def test_missing_entities_raise_not_found(repo):
    with pytest.raises(NotFoundError):
        repo.get_session("nope")
    with pytest.raises(NotFoundError):
        repo.get_branch("nope")
    with pytest.raises(NotFoundError):
        repo.get_exchange("nope")
    with pytest.raises(NotFoundError):
        repo.get_path("nope")
    assert repo.get_path(None) == ()
