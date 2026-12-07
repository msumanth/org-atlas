"""Task discovery, merging two names for the same work, the pairwise card, and card ranking."""
import pytest
from sqlalchemy import select

from app import analysis, cards, similar
from app.graph import Graph, answers_of
from app.models import Edge, Node, Person

SEND = "task:send-approved-po-list"
MATCH = "task:match-invoice-to-po"
RECEIVE = "task:receive-invoice"
BUYER, AP = "role:buyer", "role:ap-specialist"


def person(session, pid) -> Person:
    return session.get(Person, pid)


def deck(session, pid) -> list[cards.Card]:
    return cards.build_cards(Graph(session), person(session, pid), answers_of(session, pid))


def keys(session, pid) -> list[str]:
    return [c.key for c in deck(session, pid)]


def answer(session, pid, key, value):
    return cards.apply_answer(session, person(session, pid), key, value)


def snapshot(session):
    session.expire_all()
    nodes = {n.id: dict(n.props) for n in session.scalars(select(Node))}
    edges = {e.id: (e.type, e.src, e.dst, e.status, dict(e.props)) for e in session.scalars(select(Edge))}
    return nodes, edges


# --- adding a task nobody listed ----------------------------------------------------

def test_a_person_can_add_a_task_no_record_lists(session):
    card = next(c for c in deck(session, "priya") if c.key == "missing_task|0")
    assert (card.kind, card.none_label, card.max_length) == ("text", "Nothing missing", 60)

    nodes_before, edges_before = snapshot(session)
    saved = answer(session, "priya", "missing_task|0", "  chase   late deliveries. ")
    assert saved == "new task for Buyer: Chase late deliveries"
    nodes_after, edges_after = snapshot(session)

    new = "task:chase-late-deliveries"
    # The one exception to one-write-per-card: the task, and the edge tying it to her role.
    assert set(nodes_after) - set(nodes_before) == {new}
    added_edges = [edges_after[i] for i in set(edges_after) - set(edges_before)]
    assert [(kind, src, dst, status) for kind, src, dst, status, _ in added_edges] == [("performs", BUYER, new, "confirmed")]
    assert {k: v for k, v in nodes_after.items() if k != new} == nodes_before
    assert nodes_after[new]["origin"] == "reported" and nodes_after[new]["department"] == "Procurement"

    mine = keys(session, "priya")
    assert f"confirm_performs|{new}" not in mine          # she just said she does it
    for expected in (f"system|{new}", f"handoff_next|{new}", f"duration|{new}", f"frequency|{new}", "missing_task|1"):
        assert expected in mine
    colleague = next(c for c in deck(session, "dan") if c.key == f"confirm_performs|{new}")
    assert colleague.tag == "Added by a colleague"
    assert f"confirm_performs|{new}" not in keys(session, "arjun")  # not his team's

    answer(session, "priya", f"system|{new}", "outside")
    props = Graph(session).nodes[new].props
    assert props["system"] == "Outside any system" and props["outside_system"] is True
    assert f"system|{new}" not in keys(session, "dan")  # answered once, for everyone


def test_task_names_are_checked_and_nothing_missing_ends_the_question(session):
    for bad, message in [("ab", "between 3 and 60"), ("x" * 61, "between 3 and 60"), ("???", "letters or numbers"),
                         ("send approved po list", "already on your list"),
                         ("Match invoice to PO", "already listed for AP specialist")]:
        with pytest.raises(ValueError, match=message):
            answer(session, "priya", "missing_task|0", bad)
    with pytest.raises(ValueError):
        answer(session, "priya", "missing_task|0", True)
    assert len(Graph(session).tasks()) == 9

    assert answer(session, "priya", "missing_task|0", None) == "Nothing to add"
    assert not [k for k in keys(session, "priya") if k.startswith("missing_task")]
    assert len(Graph(session).tasks()) == 9


# --- two names for the same work -------------------------------------------------------

def test_name_matching_is_word_based():
    assert similar.score("Send PO list", "Send approved PO list") >= similar.ASK_FROM
    assert similar.score("Invoice matching", "Match invoice to PO") >= similar.ASK_FROM
    assert similar.score("Approve PO", "Approved POs") == 1.0
    assert similar.score("Raise purchase order", "Approve purchase order") < similar.ASK_FROM
    assert similar.score("Receive invoice", "Release payment") == 0


def test_two_names_one_team_merge_on_a_yes_and_nothing_is_deleted(session):
    answer(session, "dan", "missing_task|0", "Send PO list")
    alias = "task:send-po-list"
    answer(session, "dan", f"handoff_next|{alias}", MATCH)
    merge = "merge|" + "|".join(sorted((alias, SEND)))
    assert merge in keys(session, "dan") and merge in keys(session, "priya")
    assert merge not in keys(session, "arjun")  # neither task is his
    assert len(Graph(session).tasks()) == 10

    assert answer(session, "priya", merge, True).endswith("(now shown as one)")
    g = Graph(session)
    assert len(g.tasks()) == 9 and alias not in [t.id for t in g.tasks()]
    assert g.canon(alias) == SEND and g.also_called(SEND) == ["Send PO list"]
    assert [(h.src, h.dst, h.status) for h in g.handoffs_out(SEND)] == [(SEND, MATCH, "one_side")]  # dan's handoff, on the kept name
    assert session.get(Node, alias) is not None  # folded together on read, not deleted
    assert not [k for k in keys(session, "dan") + keys(session, "priya") if alias in k]
    assert analysis.analyse_task(g, g.nodes[SEND])["also_called"] == ["Send PO list"]
    assert any(m["status"] == "Same work, shown as one" for m in analysis.process_map(g, 0)["same_names"])


def test_two_names_across_teams_need_a_yes_from_each(session):
    answer(session, "priya", "missing_task|0", "Match invoice")
    alias = "task:match-invoice"
    merge = "merge|" + "|".join(sorted((alias, MATCH)))
    assert merge in keys(session, "priya") and merge in keys(session, "arjun")

    assert answer(session, "priya", merge, True).endswith("(waiting on the other team)")
    assert len(Graph(session).tasks()) == 10  # one team is not enough
    assert merge in keys(session, "chen")

    assert answer(session, "arjun", merge, True).endswith("(now shown as one)")
    g = Graph(session)
    assert g.canon(alias) == MATCH  # the logged name stands for both
    assert {r.id for r in g.roles_of_task(MATCH)} == {AP, BUYER}
    assert MATCH in [t.id for t in g.tasks_of_role(BUYER)]


def test_a_no_keeps_two_names_apart_for_good(session):
    answer(session, "priya", "missing_task|0", "Match invoice")
    merge = "merge|" + "|".join(sorted(("task:match-invoice", MATCH)))
    answer(session, "priya", merge, True)
    assert answer(session, "chen", merge, False).endswith("(kept apart)")
    assert len(Graph(session).tasks()) == 10
    for pid in ("arjun", "dan", "priya", "chen"):
        assert merge not in keys(session, pid)


# --- which takes longer ------------------------------------------------------------------

def test_pairwise_is_asked_only_when_the_times_given_cannot_tell(session):
    answer(session, "arjun", f"duration|{RECEIVE}", "10")
    assert not [k for k in keys(session, "arjun") if k.startswith("pairwise")]
    answer(session, "arjun", f"duration|{MATCH}", "10")  # same bucket as the other
    pair = f"pairwise|{MATCH}|{RECEIVE}"
    card = next(c for c in deck(session, "arjun") if c.key == pair)
    assert card.kind == "pair" and {o["label"] for o in card.options} == {"Match invoice to PO", "Receive invoice"}
    with pytest.raises(ValueError):
        answer(session, "arjun", pair, "task:release-payment")

    answer(session, "arjun", pair, MATCH)
    edge = session.scalar(select(Edge).where(Edge.type == "longer_than"))
    assert (edge.status, edge.props["longer"]) == ("confirmed", MATCH)
    g = Graph(session)
    assert analysis.analyse_task(g, g.nodes[MATCH])["time_conflicts"] == []

    # A colleague's minutes now say the opposite of "Match takes longer": flag it on both tasks.
    answer(session, "chen", f"duration|{RECEIVE}", "90")
    answer(session, "chen", f"duration|{MATCH}", "3")
    assert not [k for k in keys(session, "chen") if k.startswith("pairwise")]  # his own times already tell
    g = Graph(session)
    for task in (MATCH, RECEIVE):
        notes = analysis.analyse_task(g, g.nodes[task])["time_conflicts"]
        assert len(notes) == 1 and "takes longer" in notes[0]


# --- which card comes next -----------------------------------------------------------------

def test_cards_that_unblock_a_recommendation_come_first(session):
    for prop in ("structured_inputs", "explicit_rules", "needs_judgment"):
        answer(session, "arjun", f"rubric|{MATCH}|{prop}", True)
    # Match now has the three answers a score needs; Receive invoice has none.
    order = [c for c in deck(session, "chen") if c.key.startswith("rubric|")]
    receive = [i for i, c in enumerate(order) if RECEIVE in c.key]
    match = [i for i, c in enumerate(order) if MATCH in c.key]
    assert receive and match and max(receive) < min(match)
    assert order[0].why == "Needed before “Receive invoice” can get a recommendation."
    assert all(c.why == "" for c in order if MATCH in c.key)


def test_tiers_hold_follow_ups_then_waiting_colleagues_then_the_rest(session):
    answer(session, "priya", f"handoff_next|{SEND}", MATCH)
    answer(session, "arjun", f"exception|{MATCH}", True)
    rules = [k.split("|")[0] for k in keys(session, "arjun")]
    assert rules[:2] == ["exception_cause", "confirm_handoff"]
    first = {rule: rules.index(rule) for rule in dict.fromkeys(rules)}
    assert first["confirm_performs"] < first["missing_task"] < first["duration"]
    assert max(i for i, r in enumerate(rules) if r == "confirm_performs") < first["missing_task"]


def test_a_question_colleagues_agree_on_is_dropped_and_a_split_one_is_raised(session):
    session.add_all([Person(id="ap3", name="Dee V.", role_id=AP), Person(id="ap4", name="Eli M.", role_id=AP)])
    session.commit()
    agreed, split = f"rubric|{MATCH}|explicit_rules", f"rubric|{MATCH}|needs_judgment"
    answer(session, "arjun", agreed, True)
    assert agreed in keys(session, "ap3")  # one colleague is not enough to settle it
    answer(session, "chen", agreed, True)
    answer(session, "arjun", split, True)
    answer(session, "chen", split, False)

    mine = deck(session, "ap3")
    assert agreed not in [c.key for c in mine]  # two agree, nobody disagrees: asking again settles nothing
    split_card = next(c for c in mine if c.key == split)
    assert split_card.why == "Your colleagues answered this differently."
    other_match_rubric = [c for c in mine if c.key.startswith(f"rubric|{MATCH}") and c.key != split]
    assert all(split_card.priority > c.priority for c in other_match_rubric)
    with pytest.raises(cards.CardNotAvailable):
        answer(session, "ap3", agreed, True)


def test_the_demo_answers_still_run_to_the_end(session):
    from app.demo_answers import run

    run(leave={"dan"})
    summary = analysis.candidates(Graph(session))["summary"]
    # Two, not the three that stated times alone gave: the log times "Receive invoice" at under
    # half of what people said, and at that it no longer pays back.
    assert summary["tasks_total"] == 9 and summary["tasks_worth_automating"] == 2
    assert [k.split("|")[0] for k in keys(session, "arjun")] == ["timed"]  # only a timing is left for him
    assert [k.split("|")[0] for k in keys(session, "olga")][0] == "confirm_handoff"  # the one left waiting
