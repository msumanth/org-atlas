"""Things a task needs or produces: suggested from the records, settled by the people who do the task."""
import pytest
from sqlalchemy import select

from app import cards, things
from app.graph import Graph, answers_of
from app.importer import read_csv
from app.models import Edge, Node, Person
from app.privacy import forget_person
from app.seed_import import SAMPLE_DIR, SAMPLE_PROCESS, build_graph

MATCH = "task:match-invoice-to-po"
RECEIVE = "task:receive-invoice"
RAISE = "task:raise-purchase-order"
APPROVE_PO = "task:approve-purchase-order"
RELEASE = "task:release-payment"
INVOICE, PO, PURCHASE_ORDER = "artifact:invoice", "artifact:po", "artifact:purchase-order"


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


def test_things_are_read_out_of_task_names():
    assert things.objects_in("Match invoice to PO") == ["Invoice", "PO"]
    assert things.objects_in("Raise purchase order") == ["Purchase order"]
    assert things.objects_in("Send approved PO list") == ["Approved PO list"]
    assert things.objects_in("Reconcile the bank statement") == ["Bank statement"]
    assert things.objects_in("Reconcile") == []


def test_the_first_yes_makes_the_thing_and_a_second_confirms_it(session):
    key = f"needs|{MATCH}|{INVOICE}"
    card = next(c for c in deck(session, "arjun") if c.key == key)
    assert card.kind == "yesno" and "Invoice" in card.question and "Match invoice to PO" in card.question
    assert session.get(Node, INVOICE) is None  # only a suggestion so far

    answer(session, "arjun", key, True)
    thing = session.get(Node, INVOICE)
    assert (thing.type, thing.name) == ("artifact", "Invoice")
    needs = edge(session, "requires", MATCH, INVOICE)
    assert (needs.status, needs.source, needs.props["answers"]) == ("one_side", "answer", {"arjun": True})

    assert key in keys(session, "chen")  # one colleague is not enough to settle it
    answer(session, "chen", key, True)
    needs = edge(session, "requires", MATCH, INVOICE)
    assert needs.status == "confirmed" and needs.confirmed_at is not None


def test_the_only_person_who_does_a_task_settles_it_alone(session):
    answer(session, "maria", f"produces|{APPROVE_PO}|{PURCHASE_ORDER}", True)
    assert edge(session, "produces", APPROVE_PO, PURCHASE_ORDER).status == "confirmed"


def test_a_yes_and_a_no_leave_it_disputed(session):
    key = f"needs|{MATCH}|{PO}"
    answer(session, "arjun", key, True)
    answer(session, "chen", key, False)
    assert edge(session, "requires", MATCH, PO).status == "disputed"


def test_a_suggestion_everyone_declines_leaves_no_edge_and_stops_being_asked(session):
    session.add(Person(id="ap3", name="Third AP", role_id="role:ap-specialist"))
    session.commit()
    key = f"produces|{MATCH}|{PO}"
    assert key in keys(session, "ap3")
    answer(session, "arjun", key, False)
    answer(session, "chen", key, False)
    assert edge(session, "produces", MATCH, PO) is None and session.get(Node, PO) is None
    assert things.votes(Graph(session), "produces", MATCH, PO) == {"arjun": False, "chen": False}
    assert key not in keys(session, "ap3")  # two colleagues agree it is not so

    # A later yes brings it back, with the earlier answers still counted.
    session.add(Person(id="ap4", name="Fourth AP", role_id="role:ap-specialist"))
    session.commit()
    g = Graph(session)
    things.cast(session, g, person(session, "ap4"), "produces", MATCH, PO, True, name="PO")
    session.commit()
    back = edge(session, "produces", MATCH, PO)
    assert back.status == "disputed" and back.props["answers"] == {"arjun": False, "chen": False, "ap4": True}
    assert things.DECLINED not in session.get(Node, MATCH).props or not session.get(Node, MATCH).props[things.DECLINED]


def test_what_the_task_before_produces_is_suggested_as_what_this_one_needs(session):
    assert f"needs|{RECEIVE}|{PURCHASE_ORDER}" not in keys(session, "arjun")
    answer(session, "maria", f"produces|{APPROVE_PO}|{PURCHASE_ORDER}", True)  # Approve PO hands off to Receive invoice
    card = next(c for c in deck(session, "arjun") if c.key == f"needs|{RECEIVE}|{PURCHASE_ORDER}")
    assert "Approve purchase order" in card.source
    # And the other way: what the next task needs is suggested as what this one produces.
    answer(session, "arjun", f"needs|{RECEIVE}|{PURCHASE_ORDER}", True)
    assert f"produces|{APPROVE_PO}|{PURCHASE_ORDER}" not in keys(session, "maria")  # already answered
    answer(session, "arjun", f"needs|{MATCH}|{INVOICE}", True)
    assert f"produces|{RECEIVE}|{INVOICE}" in keys(session, "chen")


def test_at_most_two_open_suggestions_per_task_and_direction(session):
    for name in ("Remittance advice", "Goods receipt", "Supplier statement"):
        g = Graph(session)
        things.cast(session, g, person(session, "chen"), "requires", MATCH, things.thing_id(name), True, name=name)
        session.commit()
    open_needs = [k for k in keys(session, "arjun") if k.startswith(f"needs|{MATCH}|")]
    assert len(open_needs) == things.MAX_OPEN_SUGGESTIONS
    answer(session, "arjun", open_needs[0], True)
    assert len([k for k in keys(session, "arjun") if k.startswith(f"needs|{MATCH}|")]) == things.MAX_OPEN_SUGGESTIONS


def test_the_naming_card_comes_only_when_suggestions_ran_dry(session):
    name_card = f"name_need|{RAISE}"
    assert name_card not in keys(session, "priya")  # "Purchase order" is still to be asked
    answer(session, "priya", f"needs|{RAISE}|{PURCHASE_ORDER}", False)
    card = next(c for c in deck(session, "priya") if c.key == name_card)
    assert (card.kind, card.none_label) == ("text", "Nothing else")
    with pytest.raises(ValueError):
        answer(session, "priya", name_card, "x")
    assert answer(session, "priya", name_card, "  purchase   request. ") == "requires: Raise purchase order needs Purchase request"
    made = session.get(Node, "artifact:purchase-request")
    assert (made.name, made.props["origin"], made.props["reported_by"]) == ("Purchase request", "reported", "priya")
    assert edge(session, "requires", RAISE, made.id).status == "one_side"  # Daniel does this task too
    assert name_card not in keys(session, "priya")
    assert f"needs|{RAISE}|{made.id}" in keys(session, "dan")  # what a colleague typed becomes a yes-or-no for the others
    assert name_card not in keys(session, "dan")  # something stands now, so nobody is asked to type


def test_typing_a_thing_that_exists_votes_on_it_and_makes_no_duplicate(session):
    answer(session, "maria", f"produces|{APPROVE_PO}|{PURCHASE_ORDER}", True)
    answer(session, "priya", f"needs|{RAISE}|{PURCHASE_ORDER}", False)
    answer(session, "dan", f"needs|{RAISE}|{PURCHASE_ORDER}", False)
    answer(session, "priya", f"produces|{RAISE}|{PURCHASE_ORDER}", False)
    answer(session, "dan", f"produces|{RAISE}|{PURCHASE_ORDER}", False)
    before = session.scalars(select(Node).where(Node.type == "artifact")).all()
    answer(session, "priya", f"name_output|{RAISE}", "PURCHASE ORDER")
    session.expire_all()
    assert len(session.scalars(select(Node).where(Node.type == "artifact")).all()) == len(before)
    assert edge(session, "produces", RAISE, PURCHASE_ORDER).props["answers"] == {"priya": True, "dan": False}


def test_two_names_for_one_thing_get_a_card_and_fold_when_agreed(session):
    answer(session, "arjun", f"needs|{MATCH}|{PO}", True)
    answer(session, "chen", f"needs|{MATCH}|{PO}", True)
    answer(session, "maria", f"produces|{APPROVE_PO}|{PURCHASE_ORDER}", True)
    same = f"same_thing|{PO}|{PURCHASE_ORDER}"
    assert same in keys(session, "arjun") and same in keys(session, "maria")
    assert same not in keys(session, "sam")  # none of his tasks touch either
    card = next(c for c in deck(session, "arjun") if c.key == same)
    assert "PO" in card.question and "Purchase order" in card.question

    answer(session, "arjun", same, True)
    assert things.same(Graph(session))[PO] == PO  # one yes is not yet agreement
    answer(session, "maria", same, True)
    g = Graph(session)
    assert things.same(g)[PO] == PURCHASE_ORDER  # the fuller name stands for both
    needs = things.of_task(g, MATCH)["needs"]
    assert [(t["name"], t["also_called"], t["status"]) for t in needs] == [("Purchase order", ["PO"], "confirmed")]
    assert same not in keys(session, "chen")


def test_one_no_keeps_two_things_apart(session):
    answer(session, "arjun", f"needs|{MATCH}|{PO}", True)
    answer(session, "maria", f"produces|{APPROVE_PO}|{PURCHASE_ORDER}", True)
    same = f"same_thing|{PO}|{PURCHASE_ORDER}"
    answer(session, "arjun", same, True)
    answer(session, "maria", same, False)
    assert things.same(Graph(session))[PO] == PO
    assert same not in keys(session, "chen")


def test_forgetting_a_person_takes_their_votes_out_of_things(session):
    answer(session, "arjun", f"needs|{MATCH}|{INVOICE}", True)
    answer(session, "chen", f"needs|{MATCH}|{INVOICE}", True)
    answer(session, "chen", f"needs|{MATCH}|{PO}", True)       # only Chen vouches for this one
    answer(session, "chen", f"produces|{MATCH}|{PO}", False)
    forget_person(session, person(session, "chen"))
    assert edge(session, "requires", MATCH, INVOICE).status == "one_side"
    assert edge(session, "requires", MATCH, INVOICE).props["answers"] == {"arjun": True}
    assert edge(session, "requires", MATCH, PO) is None and session.get(Node, PO) is None
    assert things.votes(Graph(session), "produces", MATCH, PO) == {}

    # Forgetting the person whose yes held an edge up, with a no left behind: the edge goes, the no stays.
    answer(session, "arjun", f"produces|{MATCH}|{INVOICE}", False)
    session.add(Person(id="ap3", name="Third AP", role_id="role:ap-specialist"))
    session.commit()
    answer(session, "ap3", f"produces|{MATCH}|{INVOICE}", True)
    assert edge(session, "produces", MATCH, INVOICE).status == "disputed"
    forget_person(session, person(session, "ap3"))
    assert edge(session, "produces", MATCH, INVOICE) is None
    assert things.votes(Graph(session), "produces", MATCH, INVOICE) == {"arjun": False}
    assert session.get(Node, INVOICE) is not None  # still needed by the task


def test_an_update_import_keeps_things(session):
    answer(session, "arjun", f"needs|{MATCH}|{INVOICE}", True)
    rows = {kind: read_csv((SAMPLE_DIR / f"{kind}.csv").read_bytes(), kind)[0]
            for kind in ("org_chart", "loaded_cost", "event_log", "sop_tasks")}
    build_graph(session, rows, SAMPLE_PROCESS, sample=True, mode="update")
    assert edge(session, "requires", MATCH, INVOICE).props["answers"] == {"arjun": True}
    assert session.get(Node, INVOICE).name == "Invoice"


def test_merged_things_are_listed_apart_from_merged_work(session):
    from app import analysis
    answer(session, "arjun", f"needs|{MATCH}|{PO}", True)
    answer(session, "maria", f"produces|{APPROVE_PO}|{PURCHASE_ORDER}", True)
    answer(session, "arjun", f"same_thing|{PO}|{PURCHASE_ORDER}", True)
    answer(session, "maria", f"same_thing|{PO}|{PURCHASE_ORDER}", True)
    page = analysis.process_map(Graph(session), 6)
    assert page["same_names"] == []  # that list is about work, and the figures built on it do not move
    assert [(m["a"], m["b"], m["merged"], m["status"]) for m in page["same_things"]] == [
        ("PO", "Purchase order", True, "Same thing, shown as one")]


def test_an_administrators_separation_of_two_things_outlives_a_forget(session):
    answer(session, "arjun", f"needs|{MATCH}|{PO}", True)
    answer(session, "maria", f"produces|{APPROVE_PO}|{PURCHASE_ORDER}", True)
    answer(session, "arjun", f"same_thing|{PO}|{PURCHASE_ORDER}", True)
    answer(session, "maria", f"same_thing|{PO}|{PURCHASE_ORDER}", True)
    same = edge(session, "same_as", PO, PURCHASE_ORDER)
    same.status, same.props = "disputed", {**same.props, "separated_by": "admin"}
    session.commit()
    forget_person(session, person(session, "arjun"))
    assert edge(session, "same_as", PO, PURCHASE_ORDER).status == "disputed"
    assert things.same(Graph(session))[PO] == PO
