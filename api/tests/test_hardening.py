"""Named administrators, the change log, updating an import, undoing a merge, and one person's data."""
import io
import json

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import inspect, select, text

from app import cards
from app.db import engine
from app.graph import Graph, answers_of
from app.main import app
from app.migrate import migrate
from app.models import Admin, Answer, AuditEntry, Edge, Node, Person

from test_pilot import COST, LOG, MAPPING, ORG, SOP, link_for, signed_in

OWNER_TOKEN = "test-admin-token"
SEND = "task:send-approved-po-list"
MATCH = "task:match-invoice-to-po"


@pytest.fixture()
def admin(session, monkeypatch):
    monkeypatch.setenv("ORG_ATLAS_ADMIN_TOKEN", OWNER_TOKEN)
    client = TestClient(app)
    assert client.post("/api/session/admin", json={"token": OWNER_TOKEN}).status_code == 200
    return client


def answer(session, pid, key, value):
    return cards.apply_answer(session, session.get(Person, pid), key, value)


def keys(session, pid):
    return [c.key for c in cards.build_cards(Graph(session), session.get(Person, pid), answers_of(session, pid))]


def log(admin) -> list[dict]:
    return admin.get("/api/admin/audit").json()["entries"]


def upload(admin, files: dict, mode: str):
    return admin.post(
        "/api/admin/import",
        data={"process_name": "Hire to onboard", "mapping": json.dumps(MAPPING), "dayfirst": "true", "mode": mode},
        files={kind: (f"{kind}.csv", io.BytesIO(body.encode()), "text/csv") for kind, body in files.items()},
    )


# --- administrators and the change log -------------------------------------------------

def test_a_named_administrator_signs_in_with_their_own_token(admin, session):
    me = admin.get("/api/me").json()
    assert (me["name"], me["owner"]) == ("Owner", True)

    created = admin.post("/api/admin/admins", json={"name": "  Dana   Whitfield "})
    assert created.status_code == 200
    token = created.json()["token"]
    stored = session.scalars(select(Admin)).one()
    assert stored.name == "Dana Whitfield" and token not in (stored.token_hash, stored.name)  # hash only
    assert admin.post("/api/admin/admins", json={"name": "Dana Whitfield"}).status_code == 422
    assert admin.post("/api/admin/admins", json={"name": "owner"}).status_code == 422
    assert admin.post("/api/admin/admins", json={"name": "D"}).status_code == 422

    dana = TestClient(app)
    assert dana.post("/api/session/admin", json={"token": token}).status_code == 200
    me = dana.get("/api/me").json()
    assert (me["kind"], me["name"], me["owner"]) == ("admin", "Dana Whitfield", False)
    assert dana.get("/api/candidates").status_code == 200          # sees results like any administrator
    assert dana.get("/api/admin/admins").status_code == 403         # but cannot manage administrators
    assert dana.post("/api/admin/admins", json={"name": "A friend"}).status_code == 403

    assert dana.put("/api/admin/notice", json={"text": "We are mapping how invoices move."}).status_code == 200
    newest = log(admin)[0]
    assert (newest["actor"], newest["action"]) == ("Dana Whitfield", "changed the first-run notice")


def test_removing_an_administrator_ends_their_session_and_their_token(admin):
    token = admin.post("/api/admin/admins", json={"name": "Dana Whitfield"}).json()["token"]
    dana = TestClient(app)
    dana.post("/api/session/admin", json={"token": token})
    listed = admin.get("/api/admin/admins").json()["admins"]
    assert [(a["name"], a["active"]) for a in listed] == [("Dana Whitfield", True)]

    assert admin.post(f"/api/admin/admins/{listed[0]['id']}/revoke").status_code == 200
    assert dana.get("/api/candidates").status_code == 401
    assert TestClient(app).post("/api/session/admin", json={"token": token}).status_code == 401
    assert admin.post(f"/api/admin/admins/{listed[0]['id']}/revoke").status_code == 404
    assert admin.get("/api/me").json()["kind"] == "admin"           # the owner is still signed in
    assert [e["action"] for e in log(admin)][:2] == ["removed an administrator", "signed in"]


def test_the_change_log_says_who_did_what_and_holds_no_secrets(admin, session):
    link = link_for(admin, "arjun")
    numbers = admin.get("/api/admin/assumptions").json()["assumptions"]
    assert admin.put("/api/admin/assumptions", json={"assumptions": {**numbers, "daily_target": 12}}).status_code == 200
    admin.post("/api/admin/assumptions/signoff", json={"name": "Meera, Finance"})
    token = admin.post("/api/admin/admins", json={"name": "Dana Whitfield"}).json()["token"]

    entries = log(admin)
    assert [e["action"] for e in reversed(entries)] == [
        "signed in", "created a personal link", "changed the assumptions", "recorded Finance sign-off",
        "added an administrator"]
    assert all(e["actor"] == "Owner" for e in entries)
    changed = next(e for e in entries if e["action"] == "changed the assumptions")
    assert changed["detail"]["changed"] == {"daily_target": [20, 12]}
    assert next(e for e in entries if e["action"] == "created a personal link")["detail"] == {"person": "Arjun S."}

    everything = json.dumps([[e.actor, e.action, e.detail] for e in session.scalars(select(AuditEntry))])
    assert link not in everything and token not in everything and OWNER_TOKEN not in everything

    assert TestClient(app).get("/api/admin/audit").status_code == 401
    assert signed_in(admin, "arjun").get("/api/admin/audit").status_code == 403


def test_repeated_wrong_tokens_pause_administrator_sign_in(admin, monkeypatch):
    from app import auth
    guesser = TestClient(app)
    for _ in range(auth.MAX_FAILED):
        assert guesser.post("/api/session/admin", json={"token": "guess"}).status_code == 401
    assert guesser.post("/api/session/admin", json={"token": "guess"}).status_code == 429
    assert TestClient(app).post("/api/session/admin", json={"token": OWNER_TOKEN}).status_code == 429  # even the right one
    assert admin.get("/api/candidates").status_code == 200           # people already signed in carry on
    assert log(admin)[0]["action"] == "administrator sign-in paused after repeated wrong tokens"

    later = auth.FAILED[-1] + auth.FAILED_WINDOW + 1
    monkeypatch.setattr(auth, "_now", lambda: later)
    assert TestClient(app).post("/api/session/admin", json={"token": OWNER_TOKEN}).status_code == 200


def test_an_older_database_gains_the_new_column(session):
    session.commit()
    with engine.begin() as connection:
        connection.execute(text("ALTER TABLE sessions DROP COLUMN actor"))
    migrate()
    migrate()  # safe to run again
    assert "actor" in [c["name"] for c in inspect(engine).get_columns("sessions")]


# --- updating an import -----------------------------------------------------------------

def test_an_update_keeps_answers_links_and_what_people_added(admin, session):
    files = {"org_chart": ORG, "event_log": LOG, "sop_tasks": SOP, "loaded_cost": COST}
    assert upload(admin, files, "replace").status_code == 200
    ana = signed_in(admin, "e1")
    session.expire_all()
    answer(session, "e1", "duration|task:post-job", "30")
    answer(session, "e1", "missing_task|0", "Chase references")
    answers_before = len(session.scalars(select(Answer)).all())

    more = {**files,
            "org_chart": ORG + "e4,Di Marsh,Recruiter,HR\n",
            "event_log": LOG + "c4,Post job,e4,24/11/2026 09:00,ATS\nc4,Make offer,e4,28/11/2026 09:00,ATS\n"}
    reply = upload(admin, more, "update")
    assert reply.status_code == 200, reply.text
    summary = reply.json()["summary"]
    assert (summary["new_tasks"], summary["new_people"], summary["answers_kept"]) == (1, 1, answers_before)

    session.expire_all()
    g = Graph(session)
    assert g.nodes["task:post-job"].props["minutes_per_run"] == 30        # the answer is still there
    assert g.nodes["task:post-job"].props["runs_per_month"] == 4          # and the record fact was refreshed
    assert "task:chase-references" in g.nodes and "task:make-offer" in g.nodes
    assert "e4" in g.people
    assert ana.get("/api/feed/next").status_code == 200                   # still signed in
    assert admin.get("/api/me").json()["process"]["name"] == "Hire to onboard"
    assert log(admin)[0]["detail"]["mode"] == "update"

    # Someone who has left the records is kept, and said so.
    fewer = {**files, "org_chart": ORG.replace("e2,Bo Lind,Recruiter,HR\n", "")}
    reply = upload(admin, fewer, "update")
    assert "Bo Lind" in " ".join(reply.json()["warnings"])
    session.expire_all()
    assert session.get(Person, "e2") is not None

    assert upload(admin, files, "sideways").status_code == 422
    assert upload(admin, {**files, "org_chart": "Emp ID,Full Name,Job Title,Dept\n"}, "update").status_code == 422
    session.expire_all()
    assert len(session.scalars(select(Answer)).all()) == answers_before  # a refused update changes nothing


# --- undoing a merge ---------------------------------------------------------------------

def test_an_administrator_can_separate_two_names_that_were_merged(admin, session):
    answer(session, "dan", "missing_task|0", "Send PO list")
    alias = "task:send-po-list"
    first, second = sorted((alias, SEND))
    merge = f"merge|{first}|{second}"
    answer(session, "priya", merge, True)
    assert Graph(session).canon(alias) == SEND

    listed = admin.get("/api/process-map").json()["same_names"]
    pair = next(m for m in listed if m["merged"])
    assert {pair["a_id"], pair["b_id"]} == {alias, SEND}
    assert admin.post("/api/admin/same-names/separate", json={"a": SEND, "b": alias}).status_code == 200

    session.expire_all()
    g = Graph(session)
    assert g.canon(alias) == alias and len(g.tasks()) == 10
    assert merge not in keys(session, "dan") + keys(session, "priya")     # and nobody is asked again
    pair = admin.get("/api/process-map").json()["same_names"][0]
    assert (pair["merged"], pair["status"]) == (False, "Separated again by an administrator")
    assert log(admin)[0]["action"] == "separated two merged names"
    assert admin.post("/api/admin/same-names/separate", json={"a": SEND, "b": alias}).status_code == 404
    assert admin.post("/api/admin/same-names/separate", json={"a": SEND, "b": MATCH}).status_code == 404


# --- one person's data -------------------------------------------------------------------

def test_a_person_can_be_given_everything_they_answered(admin, session):
    answer(session, "arjun", f"duration|{MATCH}", "10")
    answer(session, "arjun", "missing_task|0", "Chase missing receipts")
    reply = admin.get("/api/admin/people/arjun/data")
    assert reply.status_code == 200 and "attachment" in reply.headers["content-disposition"]
    data = reply.json()
    assert data["person"]["name"] == "Arjun S." and data["person"]["role"] == "AP specialist"
    assert [(a["card"], a["answer"]) for a in data["answers"]] == [
        (f"duration|{MATCH}", "10"), ("missing_task|0", "Chase missing receipts")]
    assert data["tasks_they_added"] == ["Chase missing receipts"]
    assert log(admin)[0]["action"] == "downloaded a person's answers"
    assert admin.get("/api/admin/people/nobody/data").status_code == 404


def test_deleting_a_person_s_answers_takes_their_votes_out_of_the_map(admin, session):
    arjun = signed_in(admin, "arjun")
    old_link = link_for(admin, "arjun")
    session.expire_all()
    answer(session, "arjun", f"duration|{MATCH}", "10")
    answer(session, "chen", f"duration|{MATCH}", "30")
    answer(session, "arjun", f"exception|{MATCH}", True)
    answer(session, "arjun", f"rubric|{MATCH}|explicit_rules", True)
    answer(session, "chen", f"rubric|{MATCH}|explicit_rules", False)
    answer(session, "arjun", "missing_task|0", "Chase missing receipts")
    added = "task:chase-missing-receipts"
    card = next(c for c in cards.build_cards(Graph(session), session.get(Person, "arjun"), answers_of(session, "arjun"))
                if c.key == f"handoff_next|{added}")
    answer(session, "arjun", card.key, next(o["value"] for o in card.options if o["value"] != "end"))
    assert session.scalars(select(Edge).where(Edge.type == "hands_off_to", Edge.src == added)).all()
    session.expire_all()
    props = session.get(Node, MATCH).props
    assert props["minutes_per_run"] == 20 and props["explicit_rules"] is None  # split one each

    reply = admin.post("/api/admin/people/arjun/forget")
    assert reply.status_code == 200
    assert reply.json()["answers_deleted"] == 5

    session.expire_all()
    props = session.get(Node, MATCH).props
    assert props["minutes_per_run"] == 30 and props["duration_answers"] == {"chen": 30.0}
    assert "exception_answers" not in props and "exception_rate_reported" not in props
    assert props["explicit_rules"] is False and props["rubric_answers"] == {"explicit_rules": {"chen": False}}
    assert session.scalars(select(Answer).where(Answer.person_id == "arjun")).all() == []
    assert len(session.scalars(select(Answer).where(Answer.person_id == "chen")).all()) == 2

    # The task he added stays, since it may be real work, but no longer names him; his unconfirmed handoff goes.
    task = session.get(Node, added)
    assert task is not None and task.props["reported_by"] is None
    assert not session.scalars(select(Edge).where(Edge.type == "hands_off_to", Edge.src == added)).all()
    assert all("arjun" not in json.dumps([e.reported_by, e.confirmed_by, e.props]) for e in session.scalars(select(Edge)))
    assert all("arjun" not in json.dumps(n.props.get("duration_answers", {})) for n in session.scalars(select(Node)))

    assert session.get(Person, "arjun") is not None                      # the org chart entry is the organization's
    assert arjun.get("/api/me").json()["kind"] is None                   # signed out
    assert TestClient(app).post("/api/session/join", json={"token": old_link}).status_code == 401
    newest = log(admin)[0]
    assert newest["action"] == "deleted a person's answers" and newest["detail"]["person"] == "Arjun S."
    assert admin.post("/api/admin/people/nobody/forget").status_code == 404


def test_deleting_also_undoes_answers_written_straight_onto_the_map(admin, session):
    answer(session, "dan", "missing_task|0", "Send PO list")
    alias = "task:send-po-list"
    answer(session, "dan", f"handoff_next|{alias}", MATCH)
    handoff = session.scalars(select(Edge).where(Edge.type == "hands_off_to", Edge.src == alias)).one()
    answer(session, "arjun", f"confirm_handoff|{handoff.id}", True)      # the other side agrees
    answer(session, "arjun", f"exception|{MATCH}", True)
    answer(session, "arjun", f"exception_cause|{MATCH}", "missing")
    answer(session, "arjun", "missing_task|0", "Chase missing receipts")
    added = "task:chase-missing-receipts"
    answer(session, "arjun", f"frequency|{added}", "4")
    session.expire_all()
    assert session.get(Edge, handoff.id).status == "confirmed"
    assert session.get(Node, MATCH).props["exception_causes"] == {"missing": 1}
    assert session.get(Node, added).props["runs_per_month"] == 4

    admin.post("/api/admin/people/arjun/forget")
    session.expire_all()
    edge = session.get(Edge, handoff.id)
    assert (edge.status, edge.confirmed_by, edge.reported_by) == ("one_side", None, "dan")  # dan's claim waits again
    assert session.get(Node, MATCH).props["exception_causes"] == {}
    assert "runs_per_month" not in session.get(Node, added).props
    assert f"confirm_handoff|{handoff.id}" in keys(session, "chen")      # and a colleague is asked instead
