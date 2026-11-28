"""Teaching debrief: strengths, improvements with tips, open topics and per-turn notes."""

from __future__ import annotations

from app.analysis.debrief import build_debrief, turn_notes
from app.engine.types import Disclosure, RelationshipUpdate
from tests.conftest import make_exchange


def _with(ex, signals, before=(50, 50), after=(50, 50), **updates):
    rel = RelationshipUpdate(signals=signals, trust_before=before[0], rapport_before=before[1],
                             trust_after=after[0], rapport_after=after[1])
    return ex.model_copy(update={"relationship": rel, **updates})


def test_empty_conversation_has_a_starting_hint(case, downplayer):
    debrief = build_debrief(case, downplayer, (), (50, 50))
    assert debrief.outcome == "not_started"
    assert debrief.turns == () and debrief.improvements == ()
    assert debrief.teaching.working_diagnosis == case.working_diagnosis


def test_strengths_and_problems_link_to_their_turns(case, downplayer):
    first = _with(make_exchange(student="Hello, I'm Dr Lee. What brings you in?"),
                  ("introduction", "open_question"), (50, 50), (54, 57))
    second = _with(make_exchange(student="Do you have dyspnoea?"), ("jargon",), (54, 57), (50, 54))
    debrief = build_debrief(case, downplayer, (first, second), (50, 50))

    strengths = {s.title: s for s in debrief.strengths}
    assert strengths["You introduced yourself"].turns == (1,)
    jargon = next(i for i in debrief.improvements if i.title == "Use everyday language")
    assert jargon.turns == (2,) and jargon.quote == "Do you have dyspnoea?"
    assert jargon.tip and jargon.example
    assert debrief.arc.biggest_drop is not None and debrief.arc.biggest_drop.turns == (2,)
    assert debrief.arc.biggest_gain is not None and debrief.arc.biggest_gain.turns == (1,)
    assert "everyday language" in debrief.summary
    assert debrief.next_steps


def test_missed_good_practice_becomes_an_improvement(case, downplayer):
    path = tuple(_with(make_exchange(student=f"q{i}"), ()) for i in range(5))
    titles = [i.title for i in build_debrief(case, downplayer, path, (50, 50)).improvements]
    assert "Start by introducing yourself" in titles
    assert "Show empathy at least once" in titles
    assert "Summarise before you finish" in titles


def test_most_serious_problem_comes_first(case, downplayer):
    path = (
        _with(make_exchange(), ("jargon",)),
        _with(make_exchange(), ("inappropriate",), (50, 50), (35, 30)),
    )
    debrief = build_debrief(case, downplayer, path, (50, 50))
    assert debrief.improvements[0].title == "Avoid offensive or inappropriate remarks"


def test_turn_notes_explain_withheld_and_deferred_facts(case, downplayer):
    l3 = next(f for f in case.facts if downplayer.level_of(f).value == "L3")
    ex = _with(make_exchange(), ("empathy",),
               disclosure=Disclosure(withheld=(l3.id,), deferred=(case.facts[0].id,)))
    notes = turn_notes(case, downplayer, ex)
    kinds = [n.kind for n in notes]
    assert "strength" in kinds
    held = next(n for n in notes if n.title.startswith("The patient held something back"))
    assert case.topic_label(l3.topic) in held.title and held.tip
    assert any(n.title == "A broad question got a broad answer" for n in notes)


def test_missing_topics_put_key_areas_first(case, downplayer):
    hints = build_debrief(case, downplayer, (_with(make_exchange(), ()),), (50, 50)).missed_topics
    assert hints and hints[0].key
    assert all(h.hint for h in hints)


def test_debrief_endpoint_and_score_tips(client):
    session = client.post("/api/sessions", json={"case_id": "stable_angina_01", "persona_id": "downplayer"}).json()
    branch = session["branches"][0]["id"]
    client.post(f"/api/branches/{branch}/messages", json={"text": "Shut up, you idiot"})
    debrief = client.get(f"/api/branches/{branch}/debrief").json()
    assert debrief["outcome"] in {"completed", "walked_out"}
    assert debrief["improvements"][0]["title"] == "Avoid offensive or inappropriate remarks"
    assert debrief["turns"][0]["notes"]
    items = client.get(f"/api/branches/{branch}/score").json()["items"]
    assert any(i["tip"] for i in items if i["points"] < 0)
    missing = client.get(f"/api/branches/{branch}/history").json()["sections"][0]["groups"][0]["missing"]
    assert all("description" in m for m in missing)


def test_finished_branch_is_locked_but_can_be_retried(client):
    session = client.post("/api/sessions", json={"case_id": "stable_angina_01", "persona_id": "downplayer"}).json()
    branch = session["branches"][0]["id"]
    first = client.post(f"/api/branches/{branch}/messages", json={"text": "Hello, what brings you in?"}).json()
    finished = client.post(f"/api/branches/{branch}/finish")
    assert finished.status_code == 200 and finished.json()["finished"] is True
    assert client.post(f"/api/branches/{branch}/finish").status_code == 200  # idempotent
    assert client.get(f"/api/branches/{branch}").json()["finished"] is True
    blocked = client.post(f"/api/branches/{branch}/messages", json={"text": "One more thing"})
    assert blocked.status_code == 409
    # Retrying from a turn of the finished attempt starts a new, open branch.
    retry = client.post(f"/api/sessions/{session['id']}/fork", json={"exchange_id": first["id"]}).json()
    assert retry["finished"] is False
    assert client.post(f"/api/branches/{retry['id']}/messages", json={"text": "Any chest pain?"}).status_code == 201
    assert client.post("/api/branches/nope/finish").status_code == 404


def test_repository_refuses_appends_to_finished_branch(tmp_path):
    import pytest
    from app.storage.repository import InvalidForkError, Repository
    from app.engine.types import Classification, Disclosure, TurnOutcome

    repo = Repository(tmp_path / "t.db")
    _, branch = repo.create_session("stable_angina_01", "downplayer")
    repo.finish_branch(branch.id)
    outcome = TurnOutcome(patient_text="a", classification=Classification(), disclosure=Disclosure(),
                          said_fact_ids=(), attempts=(), fallback_used=False, timings_ms={})
    with pytest.raises(InvalidForkError, match="finished"):
        repo.append_exchange(branch, "q", outcome, depth=0)
