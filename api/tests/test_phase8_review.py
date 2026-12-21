"""Phase 8, corner cases a second reader found: upgrading, merged tasks, and what forgetting must leave alone."""
from datetime import timedelta

from fastapi.testclient import TestClient
from sqlalchemy import select

from app import cards, signoff, things
from app.graph import Graph, answers_of
from app.main import app
from app.migrate import migrate
from app.models import Edge, Node, Person, now
from app.privacy import forget_person

MATCH, RELEASE = "task:match-invoice-to-po", "task:release-payment"
APPROVE_PO, D_PO = "task:approve-purchase-order", "decision:approve-purchase-order"
TWIN, D_TWIN = "task:approve-purchase-orders", "decision:approve-purchase-orders"  # the same work under a second name
D_RELEASE = "decision:release-payment"
PM, FM = "role:procurement-manager", "role:finance-manager"
PURCHASE_ORDER, INVOICE = "artifact:purchase-order", "artifact:invoice"


def person(session, pid) -> Person:
    return session.get(Person, pid)


def keys(session, pid) -> list[str]:
    return [c.key for c in cards.build_cards(Graph(session), person(session, pid), answers_of(session, pid))]


def answer(session, pid, key, value):
    return cards.apply_answer(session, person(session, pid), key, value)


def edge(session, kind, src, dst) -> Edge | None:
    session.expire_all()
    return session.scalar(select(Edge).where(Edge.type == kind, Edge.src == src, Edge.dst == dst))


def add_twin(session, sign_off: bool = False) -> None:
    """A second name for approving purchase orders, done by the finance manager."""
    props = {"sign_off_required": True, "rubric_answers": {"sign_off_required": {"olga": True}}} if sign_off else {}
    session.add(Node(id=TWIN, type="task", name="Approve purchase orders", props={"origin": "reported", **props}))
    session.flush()
    session.add(Edge(type="performs", src=FM, dst=TWIN, props={}, source="answer", status="confirmed"))
    session.commit()
    signoff.sync(session, Graph(session))
    session.commit()


def merge(session, status: str = "confirmed") -> None:
    session.add(Edge(type="same_as", src=APPROVE_PO, dst=TWIN, props={"answers": {"maria": True, "olga": True}},
                     source="answer", status=status))
    session.commit()
    signoff.sync(session, Graph(session))
    session.commit()


def age(session, e: Edge, days: int = 400) -> None:
    e.confirmed_at = e.updated_at = e.created_at = now() - timedelta(days=days)
    session.commit()


# --- 1. a database from before this version -------------------------------------------------------
def test_starting_on_a_database_from_before_decisions_makes_them(session, monkeypatch):
    with monkeypatch.context() as before:
        before.setattr(signoff, "sync", lambda *args: None)  # 0.7.0 stored the answer and did nothing more
        answer(session, "maria", f"rubric|{APPROVE_PO}|sign_off_required", True)
    assert session.get(Node, D_PO) is None
    session.commit()  # the app is not running while a database is brought up to date

    migrate()
    migrate()  # safe to run again
    session.expire_all()
    assert session.get(Node, D_PO).props == {"task": APPROVE_PO, "active": True}
    assert len(list(session.scalars(select(Edge).where(Edge.type == "gates")))) == 1
    assert f"signoff_who|{D_PO}" in keys(session, "maria")


# --- 2. forgetting, when two names for one task each hold a vote on the same thing --------------------
def test_forgetting_one_person_leaves_a_colleagues_vote_under_the_other_task_name(session):
    add_twin(session)  # her vote is the older of the two
    session.add(Node(id=PURCHASE_ORDER, type="artifact", name="Purchase order", props={"origin": "suggested"}))
    session.flush()
    session.add(Edge(type="produces", src=TWIN, dst=PURCHASE_ORDER, props={"answers": {"olga": True}},
                     source="answer", status="confirmed", reported_by="olga", confirmed_by="olga"))
    session.commit()
    answer(session, "maria", f"produces|{APPROVE_PO}|{PURCHASE_ORDER}", True)
    merge(session)

    forget_person(session, person(session, "maria"))
    assert edge(session, "produces", APPROVE_PO, PURCHASE_ORDER) is None
    kept = edge(session, "produces", TWIN, PURCHASE_ORDER)
    assert kept is not None and kept.props["answers"] == {"olga": True}
    assert session.get(Node, PURCHASE_ORDER) is not None


# --- 3. two names for one task, each with its own sign-off ---------------------------------------------
def test_merged_tasks_have_one_sign_off_between_them(session):
    answer(session, "maria", f"rubric|{APPROVE_PO}|sign_off_required", True)
    add_twin(session, sign_off=True)
    answer(session, "olga", f"signoff_who|{D_TWIN}", FM)  # said under the second name, before the merge
    merge(session)

    assert session.get(Node, D_PO).props["active"] is True and session.get(Node, D_TWIN).props["active"] is False
    for pid in ("maria", "olga"):  # an approver stands, under either name: nobody is asked who again
        assert not [k for k in keys(session, pid) if k.startswith("signoff_who")]
    g = Graph(session)
    shown = signoff.of_task(g, APPROVE_PO)["sign_off"]
    assert shown["decision"] == D_PO and [(a["role"], a["status"]) for a in shown["approvers"]] == [("Finance manager", "confirmed")]
    assert signoff.approver_for(g, APPROVE_PO)["roles"] == ["Finance manager"]

    answer(session, "olga", f"signoff_limit|{D_PO}|{FM}", False)  # asked under the standing name, kept where it was said
    assert edge(session, "approves", FM, D_TWIN).props["has_limit"] is False

    session.add(Person(id="pm2", name="pm2", role_id=PM))
    session.commit()
    answer(session, "pm2", f"rubric|{APPROVE_PO}|sign_off_required", False)  # no longer settled as yes
    assert session.get(Node, D_PO).props["active"] is False and session.get(Node, D_TWIN).props["active"] is False
    assert signoff.of_task(Graph(session), APPROVE_PO)["sign_off"] is None
    for pid in ("maria", "olga", "pm2"):
        assert not [k for k in keys(session, pid) if k.startswith(("signoff_", "waits"))]


def test_agreeing_two_tasks_are_one_through_the_feed_brings_their_sign_offs_together(session):
    answer(session, "maria", f"rubric|{APPROVE_PO}|sign_off_required", True)
    add_twin(session, sign_off=True)
    card = f"merge|{APPROVE_PO}|{TWIN}"
    assert card in keys(session, "maria") and card in keys(session, "olga")
    answer(session, "maria", card, True)
    assert session.get(Node, D_TWIN).props["active"] is True  # one yes is not a merge
    answer(session, "olga", card, True)
    assert session.get(Node, D_PO).props["active"] is True and session.get(Node, D_TWIN).props["active"] is False


def test_separating_two_tasks_gives_each_its_own_sign_off_back(session, monkeypatch):
    answer(session, "maria", f"rubric|{APPROVE_PO}|sign_off_required", True)
    add_twin(session, sign_off=True)
    merge(session)
    assert session.get(Node, D_TWIN).props["active"] is False

    monkeypatch.setenv("ORG_ATLAS_ADMIN_TOKEN", "t")
    admin = TestClient(app)
    admin.post("/api/session/admin", json={"token": "t"})
    assert admin.post("/api/admin/same-names/separate", json={"a": APPROVE_PO, "b": TWIN}).status_code == 200
    session.expire_all()
    assert session.get(Node, D_PO).props["active"] is True and session.get(Node, D_TWIN).props["active"] is True
    assert f"signoff_who|{D_TWIN}" in keys(session, "olga")


# --- 4. a role nobody names and nobody in it agrees to ------------------------------------------------
def test_a_role_left_with_only_a_no_goes_when_the_person_who_named_it_is_forgotten(session):
    answer(session, "arjun", f"answers_for|{MATCH}", FM)
    answer(session, "olga", f"answers_for_confirm|{MATCH}|{FM}", False)
    answer(session, "sam", f"rubric|{RELEASE}|sign_off_required", True)
    answer(session, "sam", f"signoff_who|{D_RELEASE}", FM)
    answer(session, "olga", f"signoff_confirm|{D_RELEASE}|{FM}", False)
    assert edge(session, "accountable_for", FM, MATCH).status == "disputed"  # while the namer is there, the dispute shows

    forget_person(session, person(session, "arjun"))
    forget_person(session, person(session, "sam"))
    assert edge(session, "accountable_for", FM, MATCH) is None
    assert edge(session, "approves", FM, D_RELEASE) is None
    assert signoff.accountable(Graph(session), MATCH) is None


# --- 5. forgetting a person is not something anyone said, so no date moves --------------------------------
def test_forgetting_a_person_does_not_make_old_facts_look_fresh(session):
    stale_after = {"stale_after_days": 180, "currency": ""}
    answer(session, "arjun", f"answers_for|{MATCH}", FM)
    answer(session, "olga", f"answers_for_confirm|{MATCH}|{FM}", True)
    answer(session, "arjun", f"needs|{MATCH}|{INVOICE}", True)
    answer(session, "chen", f"needs|{MATCH}|{INVOICE}", True)
    said, needs = edge(session, "accountable_for", FM, MATCH), edge(session, "requires", MATCH, INVOICE)
    assert said.confirmed_at is not None and needs.status == "confirmed"
    age(session, said)
    age(session, needs)
    long_ago, as_long_ago = said.confirmed_at, needs.updated_at

    forget_person(session, person(session, "arjun"))
    said, needs = edge(session, "accountable_for", FM, MATCH), edge(session, "requires", MATCH, INVOICE)
    assert (said.status, said.confirmed_at, said.updated_at) == ("confirmed", long_ago, long_ago)  # her yes, as old as it was
    assert (needs.status, needs.updated_at) == ("one_side", as_long_ago)  # Chen's yes, as old as it was
    g = Graph(session)
    assert signoff.accountable(g, MATCH, stale_after)["stale"] is True
    assert things.of_task(g, MATCH, stale_after)["needs"][0]["stale"] is True


def test_a_fresh_yes_still_moves_the_date(session):
    answer(session, "arjun", f"needs|{MATCH}|{INVOICE}", True)
    needs = edge(session, "requires", MATCH, INVOICE)
    age(session, needs)
    answer(session, "chen", f"needs|{MATCH}|{INVOICE}", True)
    needs = edge(session, "requires", MATCH, INVOICE)
    assert needs.status == "confirmed" and now() - needs.confirmed_at < timedelta(minutes=1)
