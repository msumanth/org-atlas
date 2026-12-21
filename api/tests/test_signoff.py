"""Sign-offs: a Decision beside each task that needs one, who may give it, up to what amount, and what waits for it."""
import pytest
from sqlalchemy import select

from app import cards, signoff
from app.graph import Graph, answers_of
from app.importer import read_csv
from app.models import Edge, Node, Person
from app.privacy import export_person, forget_person
from app.seed_import import SAMPLE_DIR, SAMPLE_PROCESS, build_graph

APPROVE_PO, D_PO = "task:approve-purchase-order", "decision:approve-purchase-order"
APPROVE_RUN, D_RUN = "task:approve-payment-run", "decision:approve-payment-run"
RELEASE, D_RELEASE = "task:release-payment", "decision:release-payment"
RECEIVE = "task:receive-invoice"
PM, FM, TREASURY = "role:procurement-manager", "role:finance-manager", "role:treasury-analyst"


def person(session, pid) -> Person:
    return session.get(Person, pid)


def deck(session, pid) -> list[cards.Card]:
    return cards.build_cards(Graph(session), person(session, pid), answers_of(session, pid))


def keys(session, pid) -> list[str]:
    return [c.key for c in deck(session, pid)]


def card(session, pid, key) -> cards.Card:
    return next(c for c in deck(session, pid) if c.key == key)


def answer(session, pid, key, value):
    return cards.apply_answer(session, person(session, pid), key, value)


def edge(session, kind, src, dst) -> Edge | None:
    session.expire_all()
    return session.scalar(select(Edge).where(Edge.type == kind, Edge.src == src, Edge.dst == dst))


def needs_sign_off(session, pid, task, value=True):
    answer(session, pid, f"rubric|{task}|sign_off_required", value)


def add_person(session, pid, role):
    session.add(Person(id=pid, name=pid, role_id=role))
    session.commit()


def test_a_task_that_needs_sign_off_gets_a_decision_and_its_own_gate(session):
    assert session.get(Node, D_PO) is None
    needs_sign_off(session, "maria", APPROVE_PO)
    decision = session.get(Node, D_PO)
    assert (decision.type, decision.name) == ("decision", "Sign-off on Approve purchase order")
    assert decision.props == {"task": APPROVE_PO, "active": True}
    gate = edge(session, "gates", D_PO, APPROVE_PO)
    assert (gate.status, gate.props) == ("confirmed", {"own": True})
    assert signoff.of_task(Graph(session), APPROVE_PO)["sign_off"]["approvers"] == []

    needs_sign_off(session, "olga", APPROVE_RUN, False)
    assert session.get(Node, D_RUN) is None
    assert signoff.of_task(Graph(session), APPROVE_RUN)["sign_off"] is None


def test_naming_your_own_role_confirms_it_at_once(session):
    needs_sign_off(session, "maria", APPROVE_PO)
    who = card(session, "maria", f"signoff_who|{D_PO}")
    assert who.kind == "select" and "Approve purchase order" in who.question
    assert who.options[0] == {"value": PM, "label": "My own role (Procurement manager)"}
    assert FM in {o["value"] for o in who.options}

    answer(session, "maria", f"signoff_who|{D_PO}", PM)
    approves = edge(session, "approves", PM, D_PO)
    assert (approves.status, approves.confirmed_by, approves.props["answers"]) == ("confirmed", "maria", {"maria": True})
    assert approves.confirmed_at is not None
    assert f"signoff_confirm|{D_PO}|{PM}" not in keys(session, "maria")
    got = signoff.of_task(Graph(session), APPROVE_PO)["sign_off"]["approvers"]
    assert [(a["role"], a["status"], a["up_to"]) for a in got] == [("Procurement manager", "confirmed", None)]
    assert "maria" not in str(got)


def test_naming_another_role_waits_for_someone_in_it(session):
    needs_sign_off(session, "sam", RELEASE)
    answer(session, "sam", f"signoff_who|{D_RELEASE}", FM)
    approves = edge(session, "approves", FM, D_RELEASE)
    assert (approves.status, approves.reported_by) == ("one_side", "sam")

    confirm = f"signoff_confirm|{D_RELEASE}|{FM}"
    assert confirm in keys(session, "olga") and confirm not in keys(session, "sam")
    shown = card(session, "olga", confirm)
    assert shown.kind == "yesno" and "Release payment" in shown.question
    assert cards.BASE["confirm_performs"] < shown.priority < cards.BASE["confirm_handoff"]

    answer(session, "olga", confirm, True)
    assert edge(session, "approves", FM, D_RELEASE).status == "confirmed"
    assert confirm not in keys(session, "olga")


def test_a_no_from_the_role_named_disputes_it(session):
    needs_sign_off(session, "sam", RELEASE)
    answer(session, "sam", f"signoff_who|{D_RELEASE}", FM)
    answer(session, "olga", f"signoff_confirm|{D_RELEASE}|{FM}", False)
    assert edge(session, "approves", FM, D_RELEASE).status == "disputed"
    assert f"signoff_limit|{D_RELEASE}|{FM}" not in keys(session, "olga")
    assert signoff.approver_for(Graph(session), RELEASE)["roles"] == []
    # Sam has had his say. A colleague who also does the task is asked afresh.
    assert f"signoff_who|{D_RELEASE}" not in keys(session, "sam")
    add_person(session, "tre2", TREASURY)
    assert f"signoff_who|{D_RELEASE}" in keys(session, "tre2")


def test_a_limit_is_a_yes_then_an_amount_then_who_is_above(session):
    needs_sign_off(session, "maria", APPROVE_PO)
    answer(session, "maria", f"signoff_who|{D_PO}", PM)
    limit, amount, above = (f"{rule}|{D_PO}|{PM}" for rule in ("signoff_limit", "signoff_amount", "signoff_above"))
    assert limit in keys(session, "maria") and amount not in keys(session, "maria") and above not in keys(session, "maria")

    answer(session, "maria", limit, True)
    assert card(session, "maria", amount).kind == "number"
    assert above not in keys(session, "maria")  # the amount first, then who is above it
    with pytest.raises(ValueError):
        answer(session, "maria", amount, "a lot")
    with pytest.raises(ValueError):
        answer(session, "maria", amount, -5)
    with pytest.raises(ValueError):
        answer(session, "maria", amount, True)
    answer(session, "maria", amount, 10000)
    props = edge(session, "approves", PM, D_PO).props
    assert (props["has_limit"], props["up_to"], props["limit_status"]) == (True, 10000, "confirmed")

    assert PM not in {o["value"] for o in card(session, "maria", above).options}
    answer(session, "maria", above, FM)
    higher = edge(session, "approves", FM, D_PO)
    assert (higher.status, higher.props["above"]) == ("one_side", PM)
    assert f"signoff_confirm|{D_PO}|{FM}" in keys(session, "olga")

    g = Graph(session)
    assert signoff.approver_for(g, APPROVE_PO, 500)["roles"] == ["Procurement manager"]
    over = signoff.approver_for(g, APPROVE_PO, 25000)
    assert over["roles"] == [] and over["unconfirmed"] == ["Finance manager"]


def test_saying_there_is_no_limit_asks_nothing_more(session):
    needs_sign_off(session, "olga", APPROVE_RUN)
    answer(session, "olga", f"signoff_who|{D_RUN}", FM)
    answer(session, "olga", f"signoff_limit|{D_RUN}|{FM}", False)
    props = edge(session, "approves", FM, D_RUN).props
    assert (props["has_limit"], props["up_to"]) == (False, None)
    assert not [k for k in keys(session, "olga") if k.startswith(("signoff_amount", "signoff_above"))]
    assert signoff.approver_for(Graph(session), APPROVE_RUN, 1_000_000)["roles"] == ["Finance manager"]


def test_two_different_amounts_leave_the_limit_disputed_and_give_no_amount(session):
    add_person(session, "pm2", PM)
    needs_sign_off(session, "maria", APPROVE_PO)
    needs_sign_off(session, "pm2", APPROVE_PO)
    answer(session, "maria", f"signoff_who|{D_PO}", PM)
    for pid, typed in (("maria", 10000), ("pm2", 5000)):
        answer(session, pid, f"signoff_limit|{D_PO}|{PM}", True)
        answer(session, pid, f"signoff_amount|{D_PO}|{PM}", typed)
    props = edge(session, "approves", PM, D_PO).props
    assert (props["up_to"], props["limit_status"]) == (None, "disputed")
    g = Graph(session)
    shown = signoff.of_task(g, APPROVE_PO)["sign_off"]["approvers"][0]
    assert (shown["up_to"], shown["limit_status"]) == (None, "disputed")
    assert "10000" not in str(shown) and "5000" not in str(shown)
    asked = signoff.approver_for(g, APPROVE_PO, 500)
    assert asked["roles"] == [] and asked["disputed"] == ["Procurement manager"]


def test_the_people_who_do_the_next_task_say_whether_it_waits(session):
    needs_sign_off(session, "olga", APPROVE_RUN)
    waits = f"waits|{D_RUN}|{RELEASE}"
    assert waits in keys(session, "sam") and not [k for k in keys(session, "olga") if k.startswith("waits")]
    assert "Release payment" in card(session, "sam", waits).question and "Approve payment run" in card(session, "sam", waits).question

    answer(session, "sam", waits, True)
    gate = edge(session, "gates", D_RUN, RELEASE)
    assert (gate.status, gate.props["answers"]) == ("confirmed", {"sam": True})  # he is the only one who does it
    needs_sign_off(session, "sam", RELEASE)
    shown = signoff.of_task(Graph(session), RELEASE)
    assert shown["sign_off"]["approvers"] == []  # its own sign-off, nobody named yet
    assert [(w["task"], w["status"]) for w in shown["waits_for"]] == [("Approve payment run", "confirmed")]


def test_a_no_to_waiting_leaves_no_edge_and_is_not_asked_again(session):
    needs_sign_off(session, "maria", APPROVE_PO)
    waits = f"waits|{D_PO}|{RECEIVE}"
    answer(session, "arjun", waits, False)
    answer(session, "chen", waits, False)
    assert edge(session, "gates", D_PO, RECEIVE) is None
    assert signoff.of_task(Graph(session), RECEIVE)["waits_for"] == []
    add_person(session, "ap3", "role:ap-specialist")
    assert waits not in keys(session, "ap3")  # two colleagues agree, so a newcomer is not asked, as with things


def test_when_sign_off_is_no_longer_needed_the_decision_is_switched_off_and_keeps_its_answers(session):
    needs_sign_off(session, "maria", APPROVE_PO)
    answer(session, "maria", f"signoff_who|{D_PO}", PM)
    answer(session, "arjun", f"waits|{D_PO}|{RECEIVE}", True)
    add_person(session, "pm2", PM)
    needs_sign_off(session, "pm2", APPROVE_PO, False)  # one yes, one no: no longer settled as yes

    assert session.get(Node, D_PO).props["active"] is False
    assert edge(session, "approves", PM, D_PO).props["answers"] == {"maria": True}
    g = Graph(session)
    assert signoff.of_task(g, APPROVE_PO)["sign_off"] is None
    assert signoff.of_task(g, RECEIVE)["waits_for"] == []
    for pid in ("maria", "pm2", "chen", "olga"):
        assert not [k for k in keys(session, pid) if k.startswith(("signoff_", "waits"))]

    forget_person(session, person(session, "pm2"))  # back to yes: the Decision returns with what was said
    assert session.get(Node, D_PO).props["active"] is True
    approvers = signoff.of_task(Graph(session), APPROVE_PO)["sign_off"]["approvers"]
    assert [(a["role"], a["status"]) for a in approvers] == [("Procurement manager", "confirmed")]
    assert f"signoff_limit|{D_PO}|{PM}" in keys(session, "maria")


def test_forgetting_a_person_takes_them_out_of_sign_offs(session):
    needs_sign_off(session, "sam", RELEASE)
    answer(session, "sam", f"signoff_who|{D_RELEASE}", FM)
    answer(session, "olga", f"signoff_confirm|{D_RELEASE}|{FM}", True)
    answer(session, "olga", f"signoff_limit|{D_RELEASE}|{FM}", True)
    answer(session, "olga", f"signoff_amount|{D_RELEASE}|{FM}", 250000)
    assert "Finance manager signs off Release payment" in str(export_person(session, person(session, "sam")))

    forget_person(session, person(session, "olga"))
    approves = edge(session, "approves", FM, D_RELEASE)
    assert (approves.status, approves.confirmed_by) == ("one_side", None)
    assert "olga" not in str(approves.props) and approves.props.get("up_to") is None and approves.props.get("has_limit") is None

    forget_person(session, person(session, "sam"))  # nobody says so any more
    assert edge(session, "approves", FM, D_RELEASE) is None
    assert session.get(Node, D_RELEASE).props["active"] is False  # his yes was the only reason for it
    assert "sam" not in str(session.get(Node, D_RELEASE).props)


def test_an_update_import_keeps_decisions_and_their_edges(session):
    needs_sign_off(session, "maria", APPROVE_PO)
    answer(session, "maria", f"signoff_who|{D_PO}", PM)
    answer(session, "arjun", f"waits|{D_PO}|{RECEIVE}", True)
    rows = {kind: read_csv((SAMPLE_DIR / f"{kind}.csv").read_bytes(), kind)[0]
            for kind in ("org_chart", "loaded_cost", "event_log", "sop_tasks")}
    build_graph(session, rows, SAMPLE_PROCESS, sample=True, mode="update")
    assert session.get(Node, D_PO).props == {"task": APPROVE_PO, "active": True}
    assert edge(session, "approves", PM, D_PO).status == "confirmed"
    assert edge(session, "gates", D_PO, APPROVE_PO).props == {"own": True}
    assert edge(session, "gates", D_PO, RECEIVE).props["answers"] == {"arjun": True}
