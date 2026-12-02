import math

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app import analysis, cards
from app import assumptions as A
from app.graph import Graph, answers_of
from app.main import app
from app.models import Edge, Node, Person

SEND = "task:send-approved-po-list"
MATCH = "task:match-invoice-to-po"
RELEASE = "task:release-payment"


def person(session, pid) -> Person:
    return session.get(Person, pid)


def keys(session, pid) -> list[str]:
    p = person(session, pid)
    return [c.key for c in cards.build_cards(Graph(session), p, answers_of(session, pid))]


def answer(session, pid, key, value):
    return cards.apply_answer(session, person(session, pid), key, value)


def handoff(session, src, dst) -> Edge:
    return session.scalar(select(Edge).where(Edge.type == "hands_off_to", Edge.src == src, Edge.dst == dst))


# --- seeding from records -----------------------------------------------------

def test_import_builds_the_graph_from_records(session):
    g = Graph(session)
    assert len(g.roles()) == 5
    assert len(g.tasks()) == 9  # six from the event log, three from written procedures
    assert len(g.people) == 7
    record_handoffs = [e for e in g.edges_of("hands_off_to") if e.status == "record"]
    assert len(record_handoffs) == 5

    match = g.nodes[MATCH]
    assert match.props["origin"] == "event_log"
    assert match.props["runs_per_month"] == 139  # 120 cases plus 19 repeats
    assert match.props["rework_rate_record"] == pytest.approx(19 / 120, abs=0.001)
    assert g.role_of_task(MATCH).name == "AP specialist"
    assert g.nodes[SEND].props["outside_system"] is True


# --- the feed -----------------------------------------------------------------

def test_reported_handoff_is_confirmed_only_by_the_other_side(session):
    answer(session, "priya", f"handoff_next|{SEND}", MATCH)
    edge = handoff(session, SEND, MATCH)
    assert (edge.status, edge.reported_by, edge.source) == ("one_side", "priya", "answer")

    confirm = f"confirm_handoff|{edge.id}"
    assert confirm not in keys(session, "priya")  # not the reporter
    assert confirm not in keys(session, "dan")    # nor a colleague on the same side
    assert keys(session, "arjun")[0] == confirm   # the receiving side sees it first

    answer(session, "arjun", confirm, True)
    session.refresh(edge)
    assert (edge.status, edge.confirmed_by) == ("confirmed", "arjun")


def test_disagreement_marks_the_handoff_disputed(session):
    answer(session, "priya", f"handoff_next|{SEND}", MATCH)
    edge = handoff(session, SEND, MATCH)
    answer(session, "chen", f"confirm_handoff|{edge.id}", False)
    session.refresh(edge)
    assert edge.status == "disputed"
    assert MATCH not in [t.id for t in Graph(session).downstream(SEND)]


def test_each_answer_writes_exactly_one_thing(session):
    def snapshot():
        session.expire_all()
        nodes = {n.id: dict(n.props) for n in session.scalars(select(Node))}
        edges = {e.id: (e.status, dict(e.props)) for e in session.scalars(select(Edge))}
        return nodes, edges

    before_nodes, before_edges = snapshot()
    answer(session, "arjun", f"rubric|{MATCH}|explicit_rules", True)
    after_nodes, after_edges = snapshot()
    assert [k for k in after_nodes if after_nodes[k] != before_nodes[k]] == [MATCH]
    assert after_edges == before_edges

    answer(session, "arjun", f"confirm_performs|{MATCH}", True)
    final_nodes, final_edges = snapshot()
    assert final_nodes == after_nodes
    assert len([k for k in final_edges if final_edges[k] != after_edges[k]]) == 1


def test_a_card_the_feed_would_not_offer_is_rejected(session):
    with pytest.raises(cards.CardNotAvailable):
        answer(session, "priya", f"rubric|{RELEASE}|explicit_rules", True)  # not her task
    with pytest.raises(ValueError):
        answer(session, "arjun", f"rubric|{MATCH}|explicit_rules", "yes")
    with pytest.raises(ValueError):
        answer(session, "priya", f"handoff_next|{SEND}", "task:does-not-exist")
    answer(session, "arjun", f"rubric|{MATCH}|explicit_rules", True)
    with pytest.raises(cards.CardNotAvailable):
        answer(session, "arjun", f"rubric|{MATCH}|explicit_rules", False)  # already answered


def test_saying_a_task_is_not_yours_stops_questions_about_it(session):
    answer(session, "priya", f"confirm_performs|{SEND}", False)
    assert not [k for k in keys(session, "priya") if SEND in k]
    edge = Graph(session).performs_edge("role:buyer", SEND)
    assert edge.status == "disputed"
    answer(session, "dan", f"confirm_performs|{SEND}", True)
    session.refresh(edge)
    assert edge.status == "confirmed"


def test_exception_yes_leads_to_a_cause_card(session):
    assert f"exception_cause|{MATCH}" not in keys(session, "arjun")
    answer(session, "arjun", f"exception|{MATCH}", True)
    assert keys(session, "arjun")[0] == f"exception_cause|{MATCH}"
    answer(session, "arjun", f"exception_cause|{MATCH}", "wrong")
    assert Graph(session).nodes[MATCH].props["exception_causes"] == {"wrong": 1}


def test_skipping_writes_nothing_and_is_not_asked_again(session):
    key = f"duration|{MATCH}"
    cards.apply_answer(session, person(session, "arjun"), key, None, skip=True)
    assert key not in keys(session, "arjun")
    assert "minutes_per_run" not in Graph(session).nodes[MATCH].props


# --- analysis -----------------------------------------------------------------

def describe_match(session, error_tolerant: bool, sign_off: bool = False):
    answer(session, "arjun", f"duration|{MATCH}", "30")
    answer(session, "chen", f"duration|{MATCH}", "30")
    for prop, value in [("structured_inputs", True), ("explicit_rules", True), ("needs_judgment", False),
                        ("sign_off_required", sign_off), ("error_tolerant", error_tolerant)]:
        answer(session, "arjun", f"rubric|{MATCH}|{prop}", value)
    g = Graph(session)
    return analysis.analyse_task(g, g.nodes[MATCH])


def test_recommendation_and_payback_follow_the_stated_formulas(session):
    result = describe_match(session, error_tolerant=False)
    hours = 139 * 30 / 60
    assert result["hours_per_month"] == pytest.approx(hours, abs=0.05)
    assert result["score"] == 80  # four of five answers favour automation

    spec = A.OPTIONS["assist"]
    net = hours * spec["share_freed"] * 60 - spec["run_cost"]  # AP specialist is 60 an hour
    assist = result["options"]["assist"]
    assert assist["hours_freed"] == pytest.approx(hours * spec["share_freed"], abs=0.06)
    assert assist["payback_months"] == math.ceil(spec["build_cost"] / net)
    assert result["recommendation"]["option"] == "assist"  # mistakes are not easy to spot
    assert assist["risk"]["score"] < result["options"]["full"]["risk"]["score"]


def test_sign_off_keeps_the_task_with_a_person(session):
    result = describe_match(session, error_tolerant=True, sign_off=True)
    assert result["recommendation"]["option"] == "leave"


def test_no_recommendation_until_the_inputs_exist(session):
    g = Graph(session)
    result = analysis.analyse_task(g, g.nodes[MATCH])
    assert result["score"] is None
    assert result["recommendation"]["option"] is None
    assert "how long it takes" in result["recommendation"]["reason"]


def test_blast_radius_follows_handoffs(session):
    g = Graph(session)
    radius = analysis.blast_radius(g, g.nodes[MATCH])
    assert radius["tasks"] == ["Approve payment run", "Release payment"]
    assert radius["team_count"] == 2


def test_single_person_role_with_leftover_work_counts_no_saving(session):
    roles = {r["role"]: r for r in analysis.candidates(Graph(session))["roles"]}
    assert roles["Treasury analyst"]["saving"] == "none"  # nothing answered, nothing freed

    # Make "Release payment" worth automating. Sam is the only Treasury analyst
    # and still holds "Reconcile bank statement", so the hours are not a saving.
    answer(session, "sam", f"duration|{RELEASE}", "90")
    for prop, value in [("structured_inputs", True), ("explicit_rules", True), ("needs_judgment", False),
                        ("sign_off_required", False), ("error_tolerant", False)]:
        answer(session, "sam", f"rubric|{RELEASE}|{prop}", value)
    result = analysis.candidates(Graph(session))
    treasury = {r["role"]: r for r in result["roles"]}["Treasury analyst"]
    assert treasury["people"] == 1 and treasury["hours_freed"] > 0
    assert treasury["saving"] == "not_counted"
    assert result["summary"]["roles_unowned"] == 1


def test_process_map_draws_arrows_only_where_a_handoff_exists(session):
    data = analysis.process_map(Graph(session), 0)
    assert [lane["department"] for lane in data["lanes"]] == ["Procurement", "Finance", "Treasury"]
    finance = {t["name"]: t for t in data["lanes"][1]["tasks"]}
    assert finance["Match invoice to PO"]["follows_previous"] is True   # Receive invoice comes before it in the log
    procurement = data["lanes"][0]["tasks"]
    assert [t["name"] for t in procurement[:2]] == ["Raise purchase order", "Approve purchase order"]
    assert [t["follows_previous"] for t in procurement[:2]] == [False, True]
    unlinked = [t for t in procurement if t["name"] == "Send approved PO list"][0]
    assert unlinked["follows_previous"] is False  # nothing says what it follows


# --- HTTP ---------------------------------------------------------------------

def test_api_round_trip(session, monkeypatch):
    client = TestClient(app)
    assert len(client.get("/api/people").json()) == 7

    first = client.get("/api/feed/next", params={"person_id": "arjun"}).json()
    card = first["card"]
    assert card["kind"] == "yesno" and card["records"]
    reply = client.post("/api/feed/answer", json={"person_id": "arjun", "card_key": card["key"], "value": True})
    assert reply.status_code == 200
    body = reply.json()
    assert body["saved"] and body["card"]["key"] != card["key"]
    assert body["progress"]["answered_today"] == 1

    again = client.post("/api/feed/answer", json={"person_id": "arjun", "card_key": card["key"], "value": True})
    assert again.status_code == 409

    pm = client.get("/api/process-map").json()
    assert pm["stats"]["tasks_mapped"] == 9 and pm["stats"]["people_answering"] == 1
    assert {lane["department"] for lane in pm["lanes"]} == {"Procurement", "Finance", "Treasury"}
    assert client.get("/api/candidates").json()["summary"]["tasks_total"] == 9
    assert client.get(f"/api/candidates/{MATCH}").json()["checks"][0]["status"] == "Passed"
    assert client.get("/api/candidates/task:nope").status_code == 404

    monkeypatch.delenv("ORG_ATLAS_ALLOW_RESET", raising=False)
    assert client.post("/api/admin/reset-sample").status_code == 403
