"""End-to-end API tests in offline (mock) mode, incl. the acceptance scenario."""

from __future__ import annotations

from fastapi.testclient import TestClient

CASE_ID = "stable_angina_01"


def start(client: TestClient, persona: str = "downplayer", trust: int = 55) -> dict:
    body = {"case_id": CASE_ID, "persona_id": persona, "initial_trust": trust, "initial_rapport": 50}
    r = client.post("/api/sessions", json=body)
    assert r.status_code == 201, r.text
    return r.json()


def say(client: TestClient, branch_id: str, text: str) -> dict:
    r = client.post(f"/api/branches/{branch_id}/messages", json={"text": text})
    assert r.status_code == 201, r.text
    return r.json()


def said_ids(exchange: dict) -> set[str]:
    return {f["id"] for f in exchange["debug"]["said"]}


def test_health_and_cases(client):
    assert client.get("/api/health").json()["llm_mode"] == "mock"
    cases = client.get("/api/cases").json()
    assert {c["id"] for c in cases} == {CASE_ID, "migraine_01", "type2_diabetes_01"}
    assert all("facts" not in c and "personas" not in c for c in cases)


def test_acceptance_scenario_fork_and_compare(client):
    session = start(client)
    main_id = session["branches"][0]["id"]

    opening = say(client, main_id, "Hello, I'm Dr Lee. What brings you in today?")
    assert said_ids(opening) == {"visit_wife"}

    smoke = say(client, main_id, "Do you smoke?")
    assert said_ids(smoke) == {"smoking_status"}
    assert "smoking_amount" not in said_ids(smoke)

    other = say(client, main_id, "Do you have any allergies?")
    assert said_ids(other) == {"allergy_none"}

    fork = client.post(
        f"/api/sessions/{session['id']}/fork", json={"exchange_id": smoke["id"]}
    )
    assert fork.status_code == 201, fork.text
    fork_id = fork.json()["id"]
    assert fork.json()["name"] == "Retry from turn 2"

    fork_detail = client.get(f"/api/branches/{fork_id}").json()
    assert [e["id"] for e in fork_detail["exchanges"]] == [opening["id"], smoke["id"]]

    amount = say(client, fork_id, "How many cigarettes on a typical day?")
    assert said_ids(amount) == {"smoking_amount"}
    assert amount["turn_number"] == 3

    # Original branch is untouched.
    main_detail = client.get(f"/api/branches/{main_id}").json()
    assert [e["id"] for e in main_detail["exchanges"]] == [opening["id"], smoke["id"], other["id"]]

    cmp = client.get(
        f"/api/sessions/{session['id']}/compare", params={"a": main_id, "b": fork_id}
    ).json()
    assert cmp["fork_turn"] == 2
    gained = {f["fact_id"]: f for f in cmp["b"]["only_here"]}
    assert set(gained) == {"smoking_amount"}
    assert gained["smoking_amount"]["student_text"] == "How many cigarettes on a typical day?"
    assert gained["smoking_amount"]["turn_number"] == 3
    assert {f["fact_id"] for f in cmp["a"]["only_here"]} == {"allergy_none"}
    assert {f["fact_id"] for f in cmp["in_both"]} == {"visit_wife", "smoking_status"}
    assert cmp["b"]["first_after_fork"]["student_text"].startswith("How many")
    smoking_cue = next(c for c in cmp["a"]["followups"] if c["group_label"] == "Smoking")
    assert "Amount" in smoking_cue["unexplored"]
    assert smoking_cue["anchor"]["exchange_id"] == smoke["id"]


def test_branch_isolation_after_fork(client):
    session = start(client)
    main_id = session["branches"][0]["id"]
    smoke = say(client, main_id, "Do you smoke?")
    say(client, main_id, "How many cigarettes a day?")  # amount disclosed in main later
    fork_id = client.post(
        f"/api/sessions/{session['id']}/fork", json={"exchange_id": smoke["id"]}
    ).json()["id"]
    again = say(client, fork_id, "How many cigarettes a day?")
    # In the fork, the amount has not been said yet, so it is new again.
    assert [f["id"] for f in again["debug"]["allowed_new"]] == ["smoking_amount"]


def test_structured_history_hints_and_reveal(client):
    session = start(client)
    branch_id = session["branches"][0]["id"]
    say(client, branch_id, "Do you smoke?")

    hist = client.get(f"/api/branches/{branch_id}/history").json()
    assert hist["revealed"] is None
    social = next(s for s in hist["sections"] if s["name"] == "Social history")
    smoking = next(g for g in social["groups"] if g["group_id"] == "smoking")
    assert [c["fact_id"] for c in smoking["confirmed"]] == ["smoking_status"]
    assert {m["label"] for m in smoking["missing"]} == {"Amount", "Duration", "Quit attempts"}
    assert hist["confirmed_count"] == 1

    revealed = client.get(f"/api/branches/{branch_id}/history", params={"reveal": True}).json()
    ids = {r["fact_id"] for r in revealed["revealed"]}
    assert "smoking_amount" in ids and "smoking_status" not in ids


def test_empathy_gate_through_api(client):
    session = start(client)
    branch_id = session["branches"][0]["id"]
    cold = say(client, branch_id, "Are you worried about it?")
    assert said_ids(cold) == set()
    assert {f["id"] for f in cold["debug"]["withheld"]} == {
        "ice_concern_licence",
        "ice_concern_heart",
    }
    warm = say(client, branch_id, "That sounds stressful. Is anything worrying you about it?")
    assert said_ids(warm) == {"ice_concern_licence", "ice_concern_heart"}


def test_validation_and_errors(client):
    assert client.post("/api/sessions", json={"case_id": CASE_ID, "persona_id": "x"}).status_code == 400
    assert client.post("/api/sessions", json={"case_id": "nope", "persona_id": "x"}).status_code == 404
    session = start(client)
    branch_id = session["branches"][0]["id"]
    assert client.post(f"/api/branches/{branch_id}/messages", json={"text": "   "}).status_code == 422
    assert client.post(f"/api/branches/{branch_id}/messages", json={"text": "x" * 1001}).status_code == 422
    assert client.post("/api/branches/nope/messages", json={"text": "hi"}).status_code == 404
    assert client.get("/api/sessions/nope").status_code == 404

    other = start(client)
    ex = say(client, branch_id, "Do you smoke?")
    r = client.post(f"/api/sessions/{other['id']}/fork", json={"exchange_id": ex["id"]})
    assert r.status_code == 409
    r = client.get(
        f"/api/sessions/{other['id']}/compare",
        params={"a": branch_id, "b": other["branches"][0]["id"]},
    )
    assert r.status_code == 409


def test_session_lists_branches(client):
    session = start(client, "anxious")
    branch_id = session["branches"][0]["id"]
    ex = say(client, branch_id, "What brings you in today?")
    assert {"family_cardiac", "visit_wife"} <= {f["id"] for f in ex["debug"]["allowed_new"]}
    client.post(f"/api/sessions/{session['id']}/fork", json={"exchange_id": ex["id"], "name": "B"})
    detail = client.get(f"/api/sessions/{session['id']}").json()
    assert [b["name"] for b in detail["branches"]] == ["Original", "B"]
    assert detail["persona_label"] == "Anxious and talkative"
    assert detail["patient_name"] == "Peter Brandt"


def test_random_session_needs_no_input(client):
    r = client.post("/api/sessions")
    assert r.status_code == 201, r.text
    s = r.json()
    assert s["case_id"] in {CASE_ID, "migraine_01", "type2_diabetes_01"}
    assert s["persona_id"] in {"downplayer", "anxious", "skeptic", "embarrassed", "impatient"}
    assert 0 <= s["initial_trust"] <= 100


def test_trust_builds_through_conversation_and_fork_isolates_it(client):
    session = start(client, trust=55)
    main = session["branches"][0]["id"]
    cold = say(client, main, "Are you worried about it?")
    rel = cold["debug"]["relationship"]
    assert rel["trust_before"] == 55 and rel["trust_after"] == 55
    warm = say(client, main, "That sounds stressful. Is anything worrying you about it?")
    rel = warm["debug"]["relationship"]
    assert "empathy" in rel["signals"] and rel["trust_after"] == 63
    assert {f["id"] for f in warm["debug"]["said"]} == {"ice_concern_licence", "ice_concern_heart"}

    fork = client.post(f"/api/sessions/{session['id']}/fork", json={"exchange_id": cold["id"]}).json()
    again = say(client, fork["id"], "Are you worried about it?")
    assert again["debug"]["relationship"]["trust_before"] == 55  # trust gained later stays in main


def test_score_card(client):
    session = start(client)
    branch = session["branches"][0]["id"]
    say(client, branch, "Hello, my name is Dr Lee. What brings you in today?")
    say(client, branch, "How many cigarettes do you smoke a day?")
    card = client.get(f"/api/branches/{branch}/score").json()
    assert card["history_points"] > 0
    assert any(i["signal"] == "introduction" and i["turn_number"] == 1 for i in card["items"])
    assert card["total"] == card["history_points"] + card["communication_points"]
    assert card["turns"] == 2


def test_dev_god_view_and_options(client):
    opts = client.get("/api/dev/options").json()
    assert len(opts["cases"]) == 3 and len(opts["personas"]) == 5
    session = start(client)
    branch = session["branches"][0]["id"]
    say(client, branch, "Do you smoke?")
    god = client.get(f"/api/dev/branches/{branch}/god").json()
    assert god["working_diagnosis"].startswith("Typical (stable) angina")
    assert god["persona"]["id"] == "downplayer"
    statuses = {f["id"]: f["status"] for f in god["facts"]}
    assert statuses["smoking_status"] == "said" and statuses["smoking_amount"] == "locked"
    assert god["timeline"][0]["turn"] == 1 and god["initial_trust"] == 55


def test_dev_mode_can_be_disabled(settings):
    from dataclasses import replace

    from app.main import create_app

    locked = TestClient(create_app(replace(settings, dev_mode_allowed=False)))
    assert locked.get("/api/dev/options").status_code == 403
    assert locked.post("/api/sessions", json={"persona_id": "anxious"}).status_code == 403
    assert locked.post("/api/sessions").status_code == 201
