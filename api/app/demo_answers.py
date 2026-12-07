"""Answer the feed for every sample person, so the result views have something to show.

It goes through the same code path as a real answer (cards.apply_answer),
one card at a time. The answers are invented, like the rest of the sample.
It leaves three things deliberately unfinished so each handoff status shows
up: one confirmed, one disputed, one waiting on the other side.

    python -m app.demo_answers                # everyone answers
    python -m app.demo_answers --leave dan    # everyone except Daniel, so his feed is yours to answer
"""
import sys

from sqlalchemy import select

from . import cards
from .db import SessionLocal
from .models import Person

NEXT_STEP = {
    "Send approved PO list": "task:match-invoice-to-po",
    "Answer mismatch query": "task:match-invoice-to-po",
    "Reconcile bank statement": "task:approve-payment-run",
    "Release payment": "end",
}
MINUTES = {
    "Raise purchase order": "10", "Approve purchase order": "3", "Receive invoice": "10",
    "Match invoice to PO": "30", "Approve payment run": "3", "Release payment": "10",
    "Send approved PO list": "30", "Answer mismatch query": "10", "Reconcile bank statement": "90",
}
# structured_inputs, explicit_rules, needs_judgment, sign_off_required, error_tolerant
RUBRIC = {
    "Raise purchase order": (False, True, True, False, True),
    "Approve purchase order": (True, False, True, True, False),
    "Receive invoice": (True, True, False, False, True),
    "Match invoice to PO": (True, True, False, False, False),
    "Approve payment run": (True, False, True, True, False),
    "Release payment": (True, True, False, True, False),
    "Send approved PO list": (True, True, False, False, True),
    "Answer mismatch query": (False, False, True, False, True),
    "Reconcile bank statement": (True, True, False, False, True),
}
# Timings taken with the feed's timer, in minutes. One set agrees with what the person said, one does not.
TIMED = {
    ("priya", "Raise purchase order"): [8.5, 11.0, 9.2],
    ("sam", "Release payment"): [14.0, 17.5, 16.0],
}
RUBRIC_ORDER = ["structured_inputs", "explicit_rules", "needs_judgment", "sign_off_required", "error_tolerant"]
STOP = object()


def choose(person: Person, card: cards.Card, names: dict[str, str]):
    rule, *rest = card.key.split("|")
    task = names.get(rest[0], "") if rest else ""
    if rule == "confirm_performs":
        return True
    if rule == "handoff_next":
        return NEXT_STEP.get(task, "end")
    if rule == "confirm_handoff":
        if person.id == "olga":
            return STOP  # leave one handoff waiting on the other side
        return "Answer mismatch query" not in card.question  # and one disputed
    if rule == "duration":
        return MINUTES[task]
    if rule == "timed":
        samples = TIMED.get((person.id, task), [])
        return samples[int(rest[1])] if int(rest[1]) < len(samples) else STOP
    if rule == "frequency":
        return "4"
    if rule == "exception":
        return person.id == "arjun" and task == "Match invoice to PO"
    if rule == "exception_cause":
        return "wrong"
    if rule == "rubric":
        return RUBRIC[task][RUBRIC_ORDER.index(rest[1])]
    if rule == "volume_check":
        return "2"  # "several times a day": right for some people, a bracket out for others
    if rule == "missing_task":
        return None  # "Nothing missing"
    if rule == "pairwise":
        return card.options[0]["value"]
    if rule == "merge":
        return False
    return STOP


def run(leave: set[str] = frozenset()) -> None:
    from .graph import Graph

    with SessionLocal() as session:
        names = {n.id: n.name for n in Graph(session).nodes.values()}
        # Two passes, so confirmation cards raised by later people reach earlier ones.
        for _ in range(2):
            for person in session.scalars(select(Person).order_by(Person.id)).all():
                if person.id in leave:
                    continue
                answered = 0
                later: set[str] = set()  # timer cards nobody in the sample timed: left for later, as a person would
                while (card := cards.next_card(session, person, later)[0]) is not None:
                    value = choose(person, card, names)
                    if value is STOP and card.kind == "timer":
                        later.add(card.key)
                        continue
                    if value is STOP:
                        break
                    cards.apply_answer(session, person, card.key, value)
                    answered += 1
                print(f"{person.name}: {answered} answers")


def main() -> None:
    run(set(sys.argv[sys.argv.index("--leave") + 1:]) if "--leave" in sys.argv else set())


if __name__ == "__main__":
    main()
