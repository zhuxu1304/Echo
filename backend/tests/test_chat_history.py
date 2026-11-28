"""Chat history: listing past consultations so they can be continued or retried."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.storage.chat_history import summarize
from app.storage.repository import BranchRecord, SessionRecord
from tests.conftest import make_exchange
from tests.test_api import CASE_ID, say, start


def history(client: TestClient, **params) -> list[dict]:
    r = client.get("/api/sessions", params=params)
    assert r.status_code == 200, r.text
    return r.json()


def test_empty_sessions_are_not_listed(client):
    start(client)
    assert history(client) == []


def test_delete_consultation_removes_all_attempts_and_only_that_consultation(client):
    target = start(client)
    branch_id = target["branches"][0]["id"]
    first = say(client, branch_id, "Hello, what brings you in today?")
    fork = client.post(f"/api/sessions/{target['id']}/fork", json={"exchange_id": first["id"]})
    assert fork.status_code == 201, fork.text
    fork_id = fork.json()["id"]
    last = say(client, fork_id, "When did the chest pain start?")
    other = start(client)
    say(client, other["branches"][0]["id"], "Hello, what brings you in today?")

    endpoint = f"/api/sessions/{target['id']}"
    assert client.delete(endpoint).status_code == 204
    assert client.delete(endpoint).status_code == 204
    assert client.get(endpoint).status_code == 404
    assert [item["id"] for item in history(client)] == [other["id"]]
    repo = client.app.state.container.repo
    assert repo.list_branches(target["id"]) == ()
    assert tuple(repo.iter_exchanges(target["id"])) == ()
    assert {first["id"], last["id"]}.isdisjoint(record.id for record in repo.iter_exchanges())


def test_open_consultation_can_be_continued(client):
    session = start(client)
    branch_id = session["branches"][0]["id"]
    say(client, branch_id, "Hello, what brings you in today?")
    say(client, branch_id, "When did the chest pain start?")

    [item] = history(client)
    assert item["id"] == session["id"]
    assert item["status"] == "open"
    assert item["resume_branch_id"] == branch_id
    assert item["retry_exchange_id"] is None
    assert item["turns"] == 2
    assert item["branch_count"] == 1
    assert item["last_student_text"] == "When did the chest pain start?"
    assert item["case_id"] == CASE_ID
    assert item["patient_name"]


def test_finished_consultation_offers_fork_from_last_turn(client):
    session = start(client)
    branch_id = session["branches"][0]["id"]
    say(client, branch_id, "Hello, what brings you in today?")
    last = say(client, branch_id, "Do you smoke?")
    assert client.post(f"/api/branches/{branch_id}/finish", json={"diagnosis": "angina"}).status_code == 200

    [item] = history(client)
    assert item["status"] == "ended"
    assert item["resume_branch_id"] is None
    assert item["retry_exchange_id"] == last["id"]
    assert item["diagnosis"] == "angina"

    fork = client.post(f"/api/sessions/{session['id']}/fork", json={"exchange_id": item["retry_exchange_id"]})
    assert fork.status_code == 201
    [after] = history(client)
    assert after["status"] == "open"
    assert after["resume_branch_id"] == fork.json()["id"]
    assert after["branch_count"] == 2


def test_resume_prefers_most_recently_active_open_branch(client):
    session = start(client)
    main_id = session["branches"][0]["id"]
    first = say(client, main_id, "Hello, what brings you in today?")
    say(client, main_id, "Do you smoke?")
    fork_id = client.post(
        f"/api/sessions/{session['id']}/fork", json={"exchange_id": first["id"]}
    ).json()["id"]
    say(client, fork_id, "How does the pain feel?")

    [item] = history(client)
    assert item["resume_branch_id"] == fork_id
    assert item["turns"] == 2

    say(client, main_id, "Any family history of heart disease?")
    assert history(client)[0]["resume_branch_id"] == main_id
    assert history(client)[0]["turns"] == 3


def test_most_recent_session_first_and_limit(client):
    older = start(client)
    say(client, older["branches"][0]["id"], "Hello")
    newer = start(client)
    say(client, newer["branches"][0]["id"], "Hello")

    assert [s["id"] for s in history(client)] == [newer["id"], older["id"]]
    assert [s["id"] for s in history(client, limit=1)] == [newer["id"]]
    say(client, older["branches"][0]["id"], "What brings you in?")
    assert history(client)[0]["id"] == older["id"]


def test_new_fork_from_older_turn_is_resumed_and_reviewed(client):
    session = start(client)
    original = session["branches"][0]["id"]
    first = say(client, original, "Hello")
    say(client, original, "How long has this been going on?")
    other = start(client)
    say(client, other["branches"][0]["id"], "Hello")
    fork = client.post(f"/api/sessions/{session['id']}/fork", json={"exchange_id": first["id"]}).json()["id"]
    [latest] = history(client, limit=1)
    assert (latest["id"], latest["resume_branch_id"]) == (session["id"], fork)

    for bid, diagnosis in ((original, "Reflux"), (fork, "Stable angina")):
        assert client.post(f"/api/branches/{bid}/finish", json={"diagnosis": diagnosis}).status_code == 200
    [latest] = history(client, limit=1)
    assert (latest["status"], latest["review_branch_id"], latest["diagnosis"]) == ("ended", fork, "Stable angina")


def test_limit_is_validated(client):
    assert client.get("/api/sessions", params={"limit": 0}).status_code == 422
    assert client.get("/api/sessions", params={"limit": 500}).status_code == 422


def test_history_survives_restart(settings):
    first = TestClient(create_app(settings))
    session = start(first)
    say(first, session["branches"][0]["id"], "Hello, what brings you in today?")

    restarted = TestClient(create_app(settings))  # same database file
    [item] = history(restarted)
    assert item["id"] == session["id"]
    detail = restarted.get(f"/api/branches/{item['resume_branch_id']}").json()
    assert [e["student_text"] for e in detail["exchanges"]] == ["Hello, what brings you in today?"]
    say(restarted, item["resume_branch_id"], "When did it start?")


# ---- summarize() edge cases ------------------------------------------------


SESSION = SessionRecord("s1", CASE_ID, "downplayer", "2026-11-28T00:00:00")


def _branch(bid: str, head: str | None, finished: bool = False) -> BranchRecord:
    return BranchRecord(bid, "s1", bid, None, head, "2026-11-28T00:00:00", finished)


def test_walk_out_ends_branch_and_retries_from_previous_turn():
    first = make_exchange()
    left = make_exchange(parent_id=first.id).model_copy(update={"walked_out": True, "depth": 1})
    item = summarize(SESSION, ((_branch("b1", left.id), left),))
    assert item.status == "ended"
    assert item.resume_branch_id is None
    assert item.retry_exchange_id == first.id
    assert item.turns == 2


def test_unheard_answer_is_still_open_but_not_a_fork_point():
    first = make_exchange()
    partial = make_exchange(parent_id=first.id, playback="partial")
    open_item = summarize(SESSION, ((_branch("b1", partial.id), partial),))
    assert open_item.status == "open"
    finished = summarize(SESSION, ((_branch("b1", partial.id, finished=True), partial),))
    assert finished.retry_exchange_id == first.id


def test_resume_an_unheard_walkout_to_play_the_parting_line():
    left = make_exchange(playback="partial").model_copy(update={"walked_out": True})
    branch = _branch("b1", left.id)
    assert summarize(SESSION, ((branch, left),)).resume_branch_id == "b1"
    heard = left.model_copy(update={"playback": "full"})
    assert summarize(SESSION, ((branch, heard),)).status == "ended"


def test_session_without_branches_is_rejected():
    with pytest.raises(ValueError):
        summarize(SESSION, ())
