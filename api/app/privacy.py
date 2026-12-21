"""One person's data: hand it over, or take it out.

Taking it out is more than deleting their answer rows. Their votes are also
inside the graph (the time they gave, their yes or no on a question, a
handoff they reported), so each of those is removed and whatever was worked
out from it is worked out again from the votes that remain.

What stays: the person's entry from the org chart, and their volume in the
system log. Those are the organization's records, not answers they gave.
"""
from statistics import mean

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from . import signoff, things
from .cards import _majority, longer_than_status, same_as_status
from .graph import Graph
from .models import Acknowledgement, Answer, Edge, Invite, Node, Person, SessionToken, no_new_dates


def export_person(session: Session, person: Person) -> dict:
    role = session.get(Node, person.role_id)
    answers = session.scalars(select(Answer).where(Answer.person_id == person.id).order_by(Answer.id))
    ack = session.get(Acknowledgement, person.id)
    return {
        "person": {"id": person.id, "name": person.name, "role": role.name if role else None,
                   "department": role.props.get("department") if role else None},
        "read_the_notice_at": ack.at.isoformat() if ack else None,
        "answers": [{"card": a.card_key, "answer": "skipped" if a.value.get("skip") else a.value.get("value"),
                     "at": a.created_at.isoformat()} for a in answers],
        "tasks_they_added": [n.name for n in session.scalars(select(Node).where(Node.type == "task"))
                             if n.props.get("reported_by") == person.id],
        "things_they_named": [n.name for n in session.scalars(select(Node).where(Node.type == "artifact"))
                              if n.props.get("reported_by") == person.id],
        "roles_they_named": signoff.named_by(Graph(session), person.id),
        "handoffs_they_reported": [f"{e.src} to {e.dst}" for e in session.scalars(select(Edge).where(Edge.type == "hands_off_to"))
                                   if e.reported_by == person.id],
    }


def forget_person(session: Session, person: Person) -> dict:
    """Take everything one person said out of the map. Nobody said anything new, so no fact's date moves."""
    with no_new_dates(session):
        return _forget_person(session, person)


def _forget_person(session: Session, person: Person) -> dict:
    pid = person.id
    g = Graph(session)
    touched = 0

    for node in g.nodes.values():
        if node.type != "task":
            continue
        props = dict(node.props)
        before = dict(props)

        durations = {k: v for k, v in props.get("duration_answers", {}).items() if k != pid}
        if "duration_answers" in props:
            if durations:
                props["duration_answers"], props["minutes_per_run"] = durations, round(mean(durations.values()), 1)
            else:
                props.pop("duration_answers"), props.pop("minutes_per_run", None)

        if pid in props.get("timed_samples", {}):
            props["timed_samples"] = {k: v for k, v in props["timed_samples"].items() if k != pid}
            if not props["timed_samples"]:
                props.pop("timed_samples")

        failures = {k: v for k, v in props.get("exception_answers", {}).items() if k != pid}
        if "exception_answers" in props:
            if failures:
                props["exception_answers"] = failures
                props["exception_rate_reported"] = round(sum(1 for v in failures.values() if v) / len(failures), 3)
            else:
                props.pop("exception_answers"), props.pop("exception_rate_reported", None)

        if "rubric_answers" in props:
            kept = {}
            for prop, votes in props["rubric_answers"].items():
                votes = {k: v for k, v in votes.items() if k != pid}
                if votes:
                    kept[prop], props[prop] = votes, _majority(votes)
                else:
                    props.pop(prop, None)
            if kept:
                props["rubric_answers"] = kept
            else:
                props.pop("rubric_answers")

        if "volume_answers" in props:
            volumes = {k: v for k, v in props["volume_answers"].items() if k != pid}
            if volumes:
                props["volume_answers"] = volumes
            else:
                props.pop("volume_answers")

        if props.get("reported_by") == pid:
            props["reported_by"] = None
        if props != before:
            node.props = props
            touched += 1

    # Answers that were written straight onto a task rather than kept as a vote.
    for answer in session.scalars(select(Answer).where(Answer.person_id == pid)):
        rule, _, rest = answer.card_key.partition("|")
        node = g.nodes.get(rest.split("|")[0])
        if node is None or node.type != "task":
            continue
        props = dict(node.props)
        said = answer.value.get("value")
        if said is None:
            continue  # skipped, or nothing to add
        if rule == "frequency" and props.get("runs_per_month") == float(said):
            props.pop("runs_per_month")
        elif rule == "handoff_next" and said == "end":
            props.pop("terminal", None)
        elif rule == "system" and props.get("origin") == "reported":
            props["system"] = None
            props.pop("outside_system", None)
        elif rule == "exception_cause":
            causes = dict(props.get("exception_causes", {}))
            if causes.get(said):
                causes[said] -= 1
                if not causes[said]:
                    del causes[said]
                props["exception_causes"] = causes
        if props != node.props:
            node.props = props
            touched += 1

    # What tasks need and produce, and which sign-offs they wait for: votes on edges that only
    # exist while somebody says yes.
    touched += things.forget(session, g, pid)
    # Roles they named or spoke for, and the Decisions that hang on their sign-off answers.
    touched += signoff.forget(session, g, pid)

    for edge in list(g.edges):
        if things.owns(g, edge) or signoff.owns(edge):
            continue
        votes = edge.props.get("answers")
        mine = isinstance(votes, dict) and pid in votes
        if not (mine or edge.reported_by == pid or edge.confirmed_by == pid or edge.props.get("disputed_by") == pid):
            continue
        touched += 1
        left = {k: v for k, v in votes.items() if k != pid} if isinstance(votes, dict) else None

        if edge.type == "hands_off_to":
            if edge.reported_by == pid and edge.status == "one_side":
                session.delete(edge)  # a claim only they made, that nobody confirmed
                continue
            said_no = edge.props.get("disputed_by") == pid
            if said_no:
                edge.props = {k: v for k, v in edge.props.items() if k != "disputed_by"}
            if edge.confirmed_by == pid or said_no:
                # Their yes or no is gone, so the handoff is back to waiting for one.
                edge.status = "record" if edge.source == "record" else "one_side"
        elif edge.type in ("same_as", "longer_than"):
            if not left:
                session.delete(edge)
                continue
            if edge.type == "same_as":
                if not edge.props.get("separated_by"):  # an administrator's decision stands
                    edge.status = same_as_status(g, edge.src, edge.dst, left)
                edge.props = {**edge.props, "answers": left}
            else:
                edge.status, longer = longer_than_status(edge.src, edge.dst, left)
                edge.props = {**edge.props, "answers": left, "longer": longer}
        elif edge.type == "performs" and mine:
            edge.props = {**edge.props, "answers": left}
            if left:
                edge.status = "confirmed" if any(left.values()) else "disputed"
            else:
                # Back to what the records said; or, for a task only they vouched for, unconfirmed.
                edge.status = "record" if edge.source == "record" else "one_side"

        if edge.reported_by == pid:
            edge.reported_by = None
        if edge.confirmed_by == pid:
            edge.confirmed_by = None

    answers = session.execute(delete(Answer).where(Answer.person_id == pid)).rowcount
    session.execute(delete(Acknowledgement).where(Acknowledgement.person_id == pid))
    session.execute(delete(Invite).where(Invite.person_id == pid))
    session.execute(delete(SessionToken).where(SessionToken.person_id == pid))
    session.commit()
    return {"answers_deleted": answers, "places_in_the_map_changed": touched}
