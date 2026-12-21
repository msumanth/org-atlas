"""Phase 8: who answers for a task, what the task page shows, and the four checks that say the phase is done."""
import io
import json
import re
from contextlib import redirect_stdout
from datetime import timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text

from app import analysis, assist, cards, signoff
from app.graph import Graph, answers_of
from app.importer import read_csv
from app.main import app
from app.models import Answer, Edge, Node, Person, now
from app.privacy import export_person, forget_person
from app.seed_import import SAMPLE_DIR, SAMPLE_PROCESS, build_graph

HERE = Path(__file__).parent
MATCH, RAISE, RELEASE = "task:match-invoice-to-po", "task:raise-purchase-order", "task:release-payment"
APPROVE_PO = "task:approve-purchase-order"
BUYER, PM, FM, AP = "role:buyer", "role:procurement-manager", "role:finance-manager", "role:ap-specialist"
# Card rules that existed at v0.7.0. Everything else is new in phase 8.
OLD_RULES = {"confirm_performs", "handoff_next", "confirm_handoff", "duration", "timed", "frequency", "system",
             "volume_check", "exception", "exception_cause", "rubric", "merge", "pairwise", "missing_task"}
NEW_EDGES = ("requires", "produces", "gates", "approves", "accountable_for")


def person(session, pid) -> Person:
    return session.get(Person, pid)


def deck(session, pid) -> list[cards.Card]:
    return cards.build_cards(Graph(session), person(session, pid), answers_of(session, pid))


def keys(session, pid) -> list[str]:
    return [c.key for c in deck(session, pid)]


def answer(session, pid, key, value):
    return cards.apply_answer(session, person(session, pid), key, value)


def edge(session, kind, src, dst) -> Edge | None:
    session.expire_all()
    return session.scalar(select(Edge).where(Edge.type == kind, Edge.src == src, Edge.dst == dst))


@pytest.fixture()
def demo(session):
    """The sample with the invented answers of everyone but Daniel."""
    from app.demo_answers import run

    with redirect_stdout(io.StringIO()):
        run(leave={"dan"})
    session.expire_all()
    return session


def questions() -> dict[int, str]:
    parts = re.split(r"^\\echo 'CQ(\d+)[^\n]*\n", (HERE / "competency_questions.sql").read_text(), flags=re.MULTILINE)
    return {int(number): sql for number, sql in zip(parts[1::2], parts[2::2])}


def ask(session, number: int) -> list[tuple]:
    return [tuple(row) for row in session.execute(text(questions()[number]))]


def names_and_ids(session) -> list[str]:
    """Every person's name, and their id as it would appear in JSON."""
    return [text_ for p in session.scalars(select(Person)) for text_ in (p.name, f'"{p.id}"')]


# --- who answers for a task ---------------------------------------------------------------------
def test_naming_your_own_role_as_answering_for_a_task_settles_it(session):
    shown = next(c for c in deck(session, "maria") if c.key == f"answers_for|{APPROVE_PO}")
    assert shown.kind == "select" and "Approve purchase order" in shown.question and "today" in shown.hint
    assert shown.options[0] == {"value": PM, "label": "My own role (Procurement manager)"}
    answer(session, "maria", f"answers_for|{APPROVE_PO}", PM)
    said = edge(session, "accountable_for", PM, APPROVE_PO)
    assert (said.status, said.confirmed_by) == ("confirmed", "maria")
    got = signoff.accountable(Graph(session), APPROVE_PO)
    assert (got["role"], got["status"]) == ("Procurement manager", "confirmed") and "maria" not in str(got)


def test_naming_another_role_waits_for_it_and_a_no_disputes(session):
    answer(session, "arjun", f"answers_for|{MATCH}", FM)
    assert edge(session, "accountable_for", FM, MATCH).status == "one_side"
    assert f"answers_for|{MATCH}" not in keys(session, "chen")  # a colleague has named someone; wait for them
    confirm = f"answers_for_confirm|{MATCH}|{FM}"
    shown = next(c for c in deck(session, "olga") if c.key == confirm)
    assert shown.kind == "yesno" and "Match invoice to PO" in shown.question
    assert cards.BASE["confirm_performs"] < shown.priority < cards.BASE["confirm_handoff"]

    answer(session, "olga", confirm, False)
    assert edge(session, "accountable_for", FM, MATCH).status == "disputed"
    assert f"answers_for|{MATCH}" in keys(session, "chen")  # so the question is open again for the next person
    answer(session, "chen", f"answers_for|{MATCH}", AP)
    got = signoff.accountable(Graph(session), MATCH)
    assert (got["role"], got["status"]) == ("AP specialist", "confirmed")
    assert "AP specialist answers for Match invoice to PO" in export_person(session, person(session, "chen"))["roles_they_named"]


def test_forgetting_the_person_who_named_and_the_person_who_agreed(session):
    answer(session, "arjun", f"answers_for|{MATCH}", FM)
    answer(session, "olga", f"answers_for_confirm|{MATCH}|{FM}", True)
    forget_person(session, person(session, "arjun"))
    kept = edge(session, "accountable_for", FM, MATCH)
    assert (kept.status, kept.reported_by, kept.props.get("named_by")) == ("confirmed", None, None)  # her yes stands
    forget_person(session, person(session, "olga"))
    assert edge(session, "accountable_for", FM, MATCH) is None


# --- what people see ----------------------------------------------------------------------------
def test_the_task_page_shows_the_new_facts_with_status_and_date(demo, monkeypatch):
    monkeypatch.setenv("ORG_ATLAS_ADMIN_TOKEN", "t")
    admin = TestClient(app)
    admin.post("/api/session/admin", json={"token": "t"})
    assert TestClient(app).get(f"/api/candidates/{MATCH}").status_code == 401

    facts = admin.get(f"/api/candidates/{MATCH}").json()["facts"]
    assert [(t["name"], t["status"]) for t in facts["needs"]] == [
        ("Approved PO list", "disputed"), ("Invoice", "confirmed"), ("Purchase order", "confirmed")]
    assert facts["needs"][2]["also_called"] == ["PO"] and facts["needs"][1]["at"] and facts["needs"][1]["stale"] is False
    assert [t["name"] for t in facts["produces"]] == ["Invoice"]
    assert facts["sign_off"] is None and facts["waits_for"] == []
    assert (facts["answers_for"]["role"], facts["answers_for"]["status"]) == ("Finance manager", "confirmed")
    assert facts["currency"] == ""

    po = admin.get(f"/api/candidates/{APPROVE_PO}").json()["facts"]
    assert [(a["role"], a["status"], a["has_limit"], a["up_to"], a["above"]) for a in po["sign_off"]["approvers"]] == [
        ("Procurement manager", "confirmed", True, 10000, None),
        ("Finance manager", "confirmed", False, None, "Procurement manager")]
    release = admin.get(f"/api/candidates/{RELEASE}").json()["facts"]
    assert [(a["role"], a["status"]) for a in release["sign_off"]["approvers"]] == [("Finance manager", "one_side")]
    assert [(w["task"], w["status"]) for w in release["waits_for"]] == [("Approve payment run", "confirmed")]
    assert (release["answers_for"]["role"], release["answers_for"]["status"]) == ("Finance manager", "one_side")
    assert not [p for p in names_and_ids(demo) if p in json.dumps([facts, po, release])]

    saved = admin.put("/api/admin/assumptions", json={"assumptions": {
        **admin.get("/api/admin/assumptions").json()["assumptions"], "currency": "EUR", "stale_after_days": 30}})
    assert saved.status_code == 200
    assert admin.get(f"/api/candidates/{APPROVE_PO}").json()["facts"]["currency"] == "EUR"


def test_the_automation_outline_is_given_the_new_facts(demo, monkeypatch):
    sent = {}

    def stand_in(system, payload):
        sent.update(payload)
        return {"purpose": "p"}

    monkeypatch.setattr(assist.ai, "complete_json", stand_in)
    assist.draft_spec(demo, APPROVE_PO)
    assert sent["needs_before_it_can_start"] == [{"thing": "Purchase order", "status": "confirmed"}]
    assert sent["produces"] == [{"thing": "Purchase order", "status": "confirmed"}]
    assert sent["signed_off_by"] == [
        {"role": "Procurement manager", "status": "confirmed", "up_to": 10000},
        {"role": "Finance manager", "status": "confirmed", "above_the_limit_of": "Procurement manager"}]
    assert sent["role_that_answers_for_it"] == {"role": "Procurement manager", "status": "confirmed"}
    assert sent["waits_for_sign_off_on"] == []
    assert not [p for p in names_and_ids(demo) if p in json.dumps(sent)]


# --- done check 1: the old figures have not moved -------------------------------------------------
def only_new_keys(before, after, path="") -> list[str]:
    """Every place where `after` differs from `before` other than by having extra keys."""
    if isinstance(before, dict) and isinstance(after, dict):
        gone = [f"{path}/{k} is gone" for k in before if k not in after]
        return gone + [d for k in before if k in after for d in only_new_keys(before[k], after[k], f"{path}/{k}")]
    if isinstance(before, list) and isinstance(after, list):
        if len(before) != len(after):
            return [f"{path} has {len(after)} entries, had {len(before)}"]
        return [d for i, (b, a) in enumerate(zip(before, after)) for d in only_new_keys(b, a, f"{path}[{i}]")]
    return [] if before == after else [f"{path}: {before!r} became {after!r}"]


def test_the_sample_figures_are_what_they_were_before_phase_8(demo):
    g = Graph(demo)
    after = json.loads(json.dumps({"candidates": analysis.candidates(g), "process_map": analysis.process_map(g, 6)},
                                  sort_keys=True, default=str))
    before = json.loads((HERE / "fixtures" / "sample_figures_v0_7.json").read_text())
    assert only_new_keys(before, after) == []


# --- done check 2: questions 13 to 18 have answers ------------------------------------------------
def test_every_competency_question_runs(demo):
    assert sorted(questions()) == list(range(1, 19))
    for number in range(1, 13):
        assert ask(demo, number), f"question {number} returned nothing"


def test_questions_13_to_18_give_the_demo_answers(demo):
    needs = ask(demo, 13)
    assert ("Match invoice to PO", "Invoice", None, "confirmed") in needs
    assert ("Match invoice to PO", "PO", "Purchase order", "confirmed") in needs
    assert ("Match invoice to PO", "Approved PO list", None, "disputed") in needs  # two colleagues answered differently
    assert ("Raise purchase order", "Purchase request", None, "one_side") in needs  # typed by one of two buyers

    flows = ask(demo, 14)
    assert ("Receive invoice", "Invoice", "Match invoice to PO", "confirmed", "confirmed") in flows  # a thing two tasks share
    assert ("Approve purchase order", "Purchase order", "Match invoice to PO", "confirmed", "confirmed") in flows  # under its other name
    assert ("Approve payment run", "Payment run", "Release payment", "confirmed", "confirmed") in flows

    assert ask(demo, 15) == [("Procurement manager", "confirmed", True, 10000, "confirmed", None),
                             ("Finance manager", "confirmed", False, None, "confirmed", "Procurement manager")]

    assert ask(demo, 16) == [
        ("Approve payment run", "Approve payment run", "confirmed", True),
        ("Approve purchase order", "Approve purchase order", "confirmed", True),
        ("Receive invoice", "Approve purchase order", "confirmed", False),
        ("Release payment", "Approve payment run", "confirmed", False),
        ("Release payment", "Release payment", "confirmed", True)]

    ages = ask(demo, 17)
    assert len(ages) == len(Graph(demo).edges) and not [row for row in ages if row[4] is None or row[5]]
    old = edge(demo, "requires", MATCH, "artifact:invoice")
    old.confirmed_at = old.updated_at = now() - timedelta(days=200)
    demo.commit()
    stale = [row[:4] for row in ask(demo, 17) if row[5]]
    assert stale == [("requires", "Match invoice to PO", "Invoice", "confirmed")]
    assert signoff.facts(Graph(demo), MATCH, {"stale_after_days": 180, "currency": ""})["needs"][1]["stale"] is True

    assert ask(demo, 18) == [
        ("Answer mismatch query", "Procurement manager", "confirmed"),
        ("Approve payment run", "Finance manager", "confirmed"),
        ("Approve purchase order", "Procurement manager", "confirmed"),
        ("Match invoice to PO", "Finance manager", "confirmed"),
        ("Raise purchase order", "Procurement manager", "confirmed"),
        ("Receive invoice", "Finance manager", "confirmed"),
        ("Reconcile bank statement", "Finance manager", "one_side"),  # left waiting on purpose
        ("Release payment", "Finance manager", "one_side"),
        ("Send approved PO list", "Procurement manager", "confirmed")]


# --- done check 3: forgetting and re-importing ------------------------------------------------------
def test_forgetting_each_person_in_turn_leaves_no_trace_of_them_in_the_new_facts(demo):
    for pid in [p.id for p in demo.scalars(select(Person))]:
        forget_person(demo, person(demo, pid))
        demo.expire_all()
        for e in demo.scalars(select(Edge)):
            assert f'"{pid}"' not in json.dumps([e.props, e.reported_by, e.confirmed_by]), f"{pid} still on {e.type} {e.src} {e.dst}"
        for n in demo.scalars(select(Node)):
            # A task also holds what the records say about who did it, which forgetting does not touch.
            held = n.props.get("declined", {}) if n.type == "task" else n.props
            assert f'"{pid}"' not in json.dumps(held), f"{pid} still on {n.id}"
    # Nobody is left, so nothing anybody said is left either: no voted edge, no thing, no live Decision.
    left = [e for e in demo.scalars(select(Edge)) if e.type in NEW_EDGES and not e.props.get("own")]
    assert left == []
    assert not [n for n in demo.scalars(select(Node)) if n.type == "artifact"]
    assert not [n for n in demo.scalars(select(Node)) if n.type == "decision" and n.props["active"]]


def test_an_update_import_keeps_every_new_fact(demo):
    def snapshot():
        demo.expire_all()
        return sorted((e.type, e.src, e.dst, e.status, json.dumps(e.props, sort_keys=True))
                      for e in demo.scalars(select(Edge)) if e.type in NEW_EDGES or e.type == "same_as")

    before, nodes = snapshot(), sorted(n.id for n in demo.scalars(select(Node)) if n.type in ("artifact", "decision"))
    rows = {kind: read_csv((SAMPLE_DIR / f"{kind}.csv").read_bytes(), kind)[0]
            for kind in ("org_chart", "loaded_cost", "event_log", "sop_tasks")}
    build_graph(demo, rows, SAMPLE_PROCESS, sample=True, mode="update")
    assert snapshot() == before and len(before) > 30
    assert sorted(n.id for n in demo.scalars(select(Node)) if n.type in ("artifact", "decision")) == nodes


# --- done check 4: the feed stays short ---------------------------------------------------------------
def test_nobody_on_the_sample_is_dealt_more_than_20_new_cards(demo):
    dealt = {}
    for p in demo.scalars(select(Person)):
        answered = [a.card_key for a in demo.scalars(select(Answer).where(Answer.person_id == p.id))]
        waiting = keys(demo, p.id)
        dealt[p.id] = len([k for k in answered + waiting if k.split("|")[0] not in OLD_RULES])
    assert max(dealt.values()) <= 20, dealt
    assert min(dealt[p] for p in dealt if p != "dan") >= 7, dealt  # and everyone is asked something new


def test_the_demo_still_ends_where_it_did(demo):
    assert [k.split("|")[0] for k in keys(demo, "arjun")] == ["timed"]  # one timing away from done
    assert [k.split("|")[0] for k in keys(demo, "olga")][0] == "confirm_handoff"  # the handoff left waiting comes first
    summary = analysis.candidates(Graph(demo))["summary"]
    assert (summary["tasks_total"], summary["tasks_worth_automating"]) == (9, 2)
