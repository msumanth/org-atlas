"""Sign-in, importing real records, and editable assumptions, through the HTTP API."""
import io

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.graph import Graph
from app.main import app
from app.models import Answer, Invite, SessionToken

ADMIN_TOKEN = "test-admin-token"
MATCH = "task:match-invoice-to-po"


@pytest.fixture()
def admin(session, monkeypatch):
    monkeypatch.setenv("ORG_ATLAS_ADMIN_TOKEN", ADMIN_TOKEN)
    client = TestClient(app)
    assert client.post("/api/session/admin", json={"token": ADMIN_TOKEN}).status_code == 200
    return client


def link_for(admin, person_id: str) -> str:
    return admin.post(f"/api/admin/people/{person_id}/link").json()["token"]


def signed_in(admin, person_id: str, read_notice: bool = True) -> TestClient:
    client = TestClient(app)
    assert client.post("/api/session/join", json={"token": link_for(admin, person_id)}).status_code == 200
    if read_notice:
        assert client.post("/api/notice/ack").status_code == 200
    return client


# --- sign-in --------------------------------------------------------------------

def test_the_feed_needs_a_personal_link_and_a_read_notice(admin):
    anonymous = TestClient(app)
    assert anonymous.get("/api/feed/next").status_code == 401
    assert anonymous.get("/api/me").json()["kind"] is None

    arjun = signed_in(admin, "arjun", read_notice=False)
    me = arjun.get("/api/me").json()
    assert (me["kind"], me["name"], me["role"], me["notice_required"]) == ("person", "Arjun S.", "AP specialist", True)
    assert arjun.get("/api/feed/next").status_code == 428  # notice not read yet
    assert "demonstration" in arjun.get("/api/notice").json()["text"]
    arjun.post("/api/notice/ack")

    card = arjun.get("/api/feed/next").json()["card"]
    reply = arjun.post("/api/feed/answer", json={"card_key": card["key"], "value": True})
    assert reply.status_code == 200 and reply.json()["saved"]
    assert reply.json()["progress"]["answered_today"] == 1
    assert arjun.post("/api/feed/answer", json={"card_key": card["key"], "value": True}).status_code == 409


def test_answers_are_recorded_against_the_signed_in_person_only(admin, session):
    arjun = signed_in(admin, "arjun")
    card = arjun.get("/api/feed/next").json()["card"]
    # A person_id in the body is ignored: there is no way to answer as someone else.
    arjun.post("/api/feed/answer", json={"card_key": card["key"], "value": True, "person_id": "chen"})
    assert [a.person_id for a in session.scalars(select(Answer))] == ["arjun"]


def test_a_wrong_or_replaced_link_does_not_work(admin):
    assert TestClient(app).post("/api/session/join", json={"token": "not-a-real-token"}).status_code == 401

    first = link_for(admin, "priya")
    priya = TestClient(app)
    priya.post("/api/session/join", json={"token": first})
    assert priya.get("/api/me").json()["kind"] == "person"

    link_for(admin, "priya")  # replace the link, e.g. because it leaked
    assert TestClient(app).post("/api/session/join", json={"token": first}).status_code == 401
    assert priya.get("/api/me").json()["kind"] is None  # and the old browser is signed out


def test_only_hashes_of_links_and_sessions_are_stored(admin, session):
    token = link_for(admin, "sam")
    sam = TestClient(app)
    sam.post("/api/session/join", json={"token": token})
    cookie = sam.cookies.get("org_atlas_session")
    stored = [i.token_hash for i in session.scalars(select(Invite))] + \
             [s.token_hash for s in session.scalars(select(SessionToken))]
    assert token not in stored and cookie not in stored
    assert all(len(h) == 64 for h in stored)


def test_results_are_for_administrators_and_the_feed_is_for_people(admin):
    anonymous, arjun = TestClient(app), signed_in(admin, "arjun")
    for path in ("/api/process-map", "/api/candidates", f"/api/candidates/{MATCH}",
                 "/api/admin/people", "/api/admin/assumptions"):
        assert anonymous.get(path).status_code == 401, path
        assert arjun.get(path).status_code == 403, path
        assert admin.get(path).status_code == 200, path
    assert arjun.post("/api/admin/people/chen/link").status_code == 403
    assert arjun.post("/api/admin/load-sample").status_code == 403
    assert admin.get("/api/feed/next").status_code == 403  # an administrator cannot answer as anyone


def test_administrator_sign_in(session, monkeypatch):
    client = TestClient(app)
    monkeypatch.delenv("ORG_ATLAS_ADMIN_TOKEN", raising=False)
    assert client.post("/api/session/admin", json={"token": "anything"}).status_code == 503
    monkeypatch.setenv("ORG_ATLAS_ADMIN_TOKEN", ADMIN_TOKEN)
    assert client.post("/api/session/admin", json={"token": "wrong"}).status_code == 401
    assert client.post("/api/session/admin", json={"token": ADMIN_TOKEN}).status_code == 200
    assert client.get("/api/me").json()["kind"] == "admin"
    client.post("/api/session/logout")
    assert client.get("/api/me").json()["kind"] is None
    assert client.get("/api/candidates").status_code == 401


def test_changing_the_notice_means_everyone_reads_it_again(admin):
    arjun = signed_in(admin, "arjun")
    assert arjun.get("/api/feed/next").status_code == 200
    assert admin.put("/api/admin/notice", json={"text": "  "}).status_code == 422
    assert admin.put("/api/admin/notice", json={"text": "We are mapping how invoices move."}).status_code == 200
    assert arjun.get("/api/me").json()["notice_required"] is True
    assert arjun.get("/api/feed/next").status_code == 428
    people = {p["id"]: p for p in admin.get("/api/admin/people").json()["people"]}
    assert people["arjun"]["read_notice"] is False and people["arjun"]["link_created"]


# --- importing real records -------------------------------------------------------

ORG = "Emp ID,Full Name,Job Title,Dept\ne1,Ana Ruiz,Recruiter,HR\ne2,Bo Lind,Recruiter,HR\ne3,Cy Okoye,IT technician,IT\n"
LOG = ("Case,Step,Who,When,App\n"
       "c1,Post job,e1,03/11/2026 09:00,ATS\nc1,Screen candidates,e1,05/11/2026 10:00,ATS\nc1,Create accounts,e3,20/11/2026 08:00,Directory\n"
       "c2,Post job,e2,04/11/2026 09:00,ATS\nc2,Screen candidates,e2,06/11/2026 10:00,ATS\nc2,Create accounts,e3,21/11/2026 08:00,Directory\n"
       "c3,Post job,e1,10/11/2026 09:00,ATS\nc3,Screen candidates,x9,12/11/2026 10:00,ATS\n")
SOP = "Activity,Owner,Tool,How often\nSend welcome email,Recruiter,Email,weekly\nOrder laptop,IT technician,,sometimes\n"
COST = "Job Title,Rate\nRecruiter,$48.50\nIT technician,62\nJanitor,30\n"
MAPPING = {
    "org_chart": {"person_id": "Emp ID", "name": "Full Name", "role": "Job Title", "department": "Dept"},
    "event_log": {"case_id": "Case", "activity": "Step", "user": "Who", "timestamp": "When", "system": "App"},
    "sop_tasks": {"task": "Activity", "role": "Owner", "system": "Tool", "frequency": "How often"},
    "loaded_cost": {"role": "Job Title", "hourly_rate": "Rate"},
}


def upload(admin, files: dict, mapping=MAPPING, name="Hire to onboard", dayfirst="true"):
    import json
    return admin.post(
        "/api/admin/import",
        data={"process_name": name, "mapping": json.dumps(mapping), "dayfirst": dayfirst},
        files={kind: (f"{kind}.csv", io.BytesIO(text.encode()), "text/csv") for kind, text in files.items()},
    )


def test_import_with_mapped_columns_replaces_the_sample(admin, session):
    arjun = signed_in(admin, "arjun")
    card = arjun.get("/api/feed/next").json()["card"]
    arjun.post("/api/feed/answer", json={"card_key": card["key"], "value": True})

    reply = upload(admin, {"org_chart": ORG, "event_log": LOG, "sop_tasks": SOP, "loaded_cost": COST})
    assert reply.status_code == 200, reply.text
    body = reply.json()
    assert body["summary"] == {"roles": 2, "tasks": 5, "systems": 4, "people": 3, "handoffs_from_records": 2,
                               "tasks_with_logged_time": 0}
    notes = " ".join(body["warnings"])
    assert "x9" in notes            # a log user missing from the org chart
    assert "sometimes" in notes     # a frequency it could not read
    assert "Janitor" in notes       # a cost for a role nobody holds

    session.expire_all()
    g = Graph(session)
    assert sorted(g.people) == ["e1", "e2", "e3"]
    assert g.role_of_task("task:create-accounts").name == "IT technician"
    assert g.nodes["role:recruiter"].props["hourly_rate"] == 48.5
    # dd/mm dates were read day first: the log covers November, so about one month
    assert g.nodes["task:post-job"].props["runs_per_month"] == 3
    assert g.nodes["task:order-laptop"].props["outside_system"] is True
    assert session.scalars(select(Answer)).all() == []          # the sample's answers are gone
    assert arjun.get("/api/me").json()["kind"] is None           # and so is the sample's person
    assert admin.get("/api/me").json()["process"] == {"name": "Hire to onboard", "sample": False}

    ana = signed_in(admin, "e1")
    assert ana.get("/api/feed/next").json()["card"]["question"].startswith("You do")


def test_a_bad_file_is_reported_by_row_and_changes_nothing(admin, session):
    broken_org = ORG + "e1,Ana Again,Recruiter,HR\ne5,,,\n"
    broken_log = LOG + "c4,Post job,e1,not a date,ATS\n"
    reply = upload(admin, {"org_chart": broken_org, "event_log": broken_log})
    assert reply.status_code == 422
    errors = " ".join(reply.json()["detail"]["errors"])
    assert "Org chart, row 5" in errors and "more than once" in errors
    assert "Org chart, row 6" in errors and "missing role, department" in errors
    assert "Event log, row 10" in errors and "not a date" in errors

    wrong_columns = upload(admin, {"org_chart": ORG, "event_log": LOG}, mapping={})
    assert wrong_columns.status_code == 422
    assert "no column “person_id”" in " ".join(wrong_columns.json()["detail"]["errors"])

    unknown_role = upload(admin, {"org_chart": ORG, "sop_tasks": "Activity,Owner,Tool,How often\nFile forms,Clerk,,\n"})
    assert "Clerk" in " ".join(unknown_role.json()["detail"]["errors"])

    assert upload(admin, {"org_chart": ORG}).status_code == 422  # people but no tasks

    session.expire_all()
    assert len(Graph(session).tasks()) == 9  # still the sample, untouched
    assert admin.get("/api/me").json()["process"]["sample"] is True


def test_the_sample_can_be_loaded_again(admin):
    upload(admin, {"org_chart": ORG, "event_log": LOG})
    assert admin.post("/api/admin/load-sample").json()["summary"]["tasks"] == 9
    assert admin.get("/api/me").json()["process"] == {"name": "Procure to pay", "sample": True}


# --- assumptions ------------------------------------------------------------------

def describe_match(admin):
    for person in ("arjun", "chen"):
        client = signed_in(admin, person)
        assert client.post("/api/feed/answer", json={"card_key": f"duration|{MATCH}", "value": "30"}).status_code == 200
        if person == "arjun":
            for prop, value in [("structured_inputs", True), ("explicit_rules", True), ("needs_judgment", False),
                                ("sign_off_required", False), ("error_tolerant", False)]:
                client.post("/api/feed/answer", json={"card_key": f"rubric|{MATCH}|{prop}", "value": value})


def finance_check(admin) -> dict:
    return admin.get(f"/api/candidates/{MATCH}").json()["checks"][-1]


def test_editing_assumptions_changes_the_numbers_and_needs_a_new_sign_off(admin):
    describe_match(admin)
    before = admin.get(f"/api/candidates/{MATCH}").json()
    assert before["recommendation"]["option"] == "assist"
    assert before["options"]["assist"]["payback_months"] == 4

    assert admin.post("/api/admin/assumptions/signoff", json={"name": " "}).status_code == 422
    admin.post("/api/admin/assumptions/signoff", json={"name": "Dana F."})
    check = finance_check(admin)
    assert check["done"] is True and "Dana F." in check["status"]

    numbers = admin.get("/api/admin/assumptions").json()["assumptions"]
    numbers["options"]["assist"]["build_cost"] = 20000
    saved = admin.put("/api/admin/assumptions", json={"assumptions": numbers})
    assert saved.status_code == 200 and saved.json()["signoff"] is None
    assert admin.get(f"/api/candidates/{MATCH}").json()["options"]["assist"]["payback_months"] == 8
    assert finance_check(admin) == {"name": "Finance signed off costs", "status": "Waiting", "done": False}

    numbers["options"]["full"]["share_freed"] = 1.5
    numbers["daily_target"] = "lots"
    rejected = admin.put("/api/admin/assumptions", json={"assumptions": numbers})
    assert rejected.status_code == 422
    assert "share of hours freed" in rejected.json()["detail"] and "Daily target" in rejected.json()["detail"]


def test_a_role_without_a_loaded_rate_gets_no_recommendation(admin):
    describe_match(admin)
    numbers = admin.get("/api/admin/assumptions").json()["assumptions"]
    admin.put("/api/admin/assumptions", json={"assumptions": numbers, "rates": {"role:ap-specialist": None}})
    result = admin.get(f"/api/candidates/{MATCH}").json()
    assert result["recommendation"]["option"] is None
    assert "loaded hourly rate" in result["recommendation"]["reason"]

    admin.put("/api/admin/assumptions", json={"assumptions": numbers, "rates": {"role:ap-specialist": 120}})
    assert admin.get(f"/api/candidates/{MATCH}").json()["options"]["assist"]["payback_months"] == 2
    assert admin.put("/api/admin/assumptions", json={"assumptions": numbers, "rates": {"role:nope": 5}}).status_code == 422
