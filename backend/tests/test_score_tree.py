from __future__ import annotations

import pytest

from app.analysis.score_tree import build_score_tree
from app.analysis.scoring import COMMUNICATION_BASE
from app.engine.types import RelationshipUpdate
from tests.conftest import make_exchange


def _ex(said=(), signals=(), parent=None, trust=50):
    rel = RelationshipUpdate(signals=signals, trust_after=trust, rapport_after=50)
    return make_exchange(said=said, parent_id=parent).model_copy(update={"relationship": rel})


def test_shared_prefix_is_identical_and_fork_turn_is_detected(case):
    t1 = _ex(said=("visit_wife",), signals=("introduction",))
    t2 = _ex(said=("smoking_status",), parent=t1.id)
    original_t3 = _ex(said=("allergy_none",), parent=t2.id)
    fork_t3 = _ex(said=("smoking_amount",), parent=t2.id)
    tree = build_score_tree(
        case,
        (55, 50),
        [
            ("orig", "Original", None, (t1, t2, original_t3)),
            ("fork", "Retry from turn 2", t2.id, (t1, t2, fork_t3)),
        ],
    )
    orig, fork = tree.branches
    assert orig.is_original and not fork.is_original
    assert (orig.fork_turn, fork.fork_turn) == (0, 2)
    assert orig.points[:2] == fork.points[:2]  # turns before the fork keep their fixed scores
    assert orig.points[2].exchange_id != fork.points[2].exchange_id
    assert tree.initial_total == COMMUNICATION_BASE
    # the fork's turn 3 gained a weight-3 fact, the original's a weight-1 fact
    assert fork.points[2].delta > orig.points[2].delta > 0
    assert fork.points[2].gained == ("Smoking: Amount",)
    assert fork.final_total == fork.points[-1].total


def test_deltas_sum_to_final_total(case):
    t1 = _ex(said=("visit_wife",), signals=("introduction", "open_question"))
    t2 = _ex(said=("pain_trigger",), signals=("jargon",), parent=t1.id)
    tree = build_score_tree(case, (50, 50), [("b", "Original", None, (t1, t2))])
    points = tree.branches[0].points
    assert tree.initial_total + sum(p.delta for p in points) == points[-1].total
    assert points[1].signals == ("jargon",)


def test_empty_branch_and_no_branches(case):
    tree = build_score_tree(case, (50, 50), [("b", "Original", None, ())])
    assert tree.branches[0].points == () and tree.branches[0].final_total == 0
    with pytest.raises(ValueError):
        build_score_tree(case, (50, 50), [])


def test_score_tree_endpoint(client):
    body = {"case_id": "stable_angina_01", "persona_id": "downplayer", "initial_trust": 55, "initial_rapport": 50}
    s = client.post("/api/sessions", json=body).json()
    main = s["branches"][0]["id"]
    first = client.post(f"/api/branches/{main}/messages", json={"text": "Do you smoke?"}).json()
    client.post(f"/api/branches/{main}/messages", json={"text": "Any allergies?"})
    fork = client.post(f"/api/sessions/{s['id']}/fork", json={"exchange_id": first["id"]}).json()
    client.post(f"/api/branches/{fork['id']}/messages", json={"text": "How many cigarettes a day?"})

    tree = client.get(f"/api/sessions/{s['id']}/score-tree").json()
    assert tree["original_branch_id"] == main
    orig, practice = tree["branches"]
    assert [p["turn"] for p in orig["points"]] == [1, 2]
    assert practice["fork_turn"] == 1
    assert practice["points"][0] == orig["points"][0]
    assert practice["final_total"] == practice["points"][-1]["total"]
    assert client.get("/api/sessions/nope/score-tree").status_code == 404
