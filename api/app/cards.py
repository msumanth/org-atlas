"""The question feed: rules find a gap in the graph, a template words the card.

Two promises this module keeps:

1. Every card writes exactly one edge or one property (see WRITERS).
2. A handoff one person reports becomes a confirmation card for the other
   side. It is only "confirmed" when both agree.

No language model is involved. Card keys are "<rule>|<target id>[|<extra>]".
"""
from dataclasses import asdict, dataclass, field
from statistics import mean

from sqlalchemy.orm import Session

from .graph import Graph, answers_of
from .models import Answer, Edge, Person

HANDOFF_OPTION_LIMIT = 5

DURATION_OPTIONS = [("3", "Under 5 minutes"), ("10", "5 to 15 minutes"), ("30", "15 to 60 minutes"), ("90", "Over an hour")]
FREQUENCY_OPTIONS = [("21", "Every day"), ("4", "Every week"), ("1", "Every month"), ("0.25", "Less often")]
CAUSE_OPTIONS = [
    ("missing", "Information was missing"),
    ("wrong", "Information was wrong"),
    ("late", "It arrived late"),
    ("other", "Something else"),
]
# property, question, what a "yes" means in words for the records line
RUBRIC = [
    ("structured_inputs", "does everything you need arrive in a system or a fixed form?", "structured inputs"),
    ("explicit_rules", "could the steps be written down as rules a new person could follow?", "explicit rules"),
    ("needs_judgment", "does it usually need a judgment call?", "judgment required"),
    ("sign_off_required", "does a named person have to sign it off, by policy or law?", "sign-off required"),
    ("error_tolerant", "if it is done wrong, is that easy to spot and undo?", "error tolerance"),
]


class CardNotAvailable(Exception):
    pass


@dataclass
class Card:
    key: str
    kind: str  # "yesno" or "select"
    chip: str
    tag: str
    source: str
    question: str
    hint: str
    records: str
    priority: int
    options: list[dict] = field(default_factory=list)

    def public(self) -> dict:
        data = asdict(self)
        data.pop("priority")
        return data


def _opts(pairs) -> list[dict]:
    return [{"value": v, "label": label} for v, label in pairs]


def _yes(answers: dict, key: str) -> bool | None:
    value = answers.get(key)
    return None if value is None or value.get("skip") else value.get("value")


def build_cards(g: Graph, person: Person, answers: dict[str, dict]) -> list[Card]:
    role = g.nodes[person.role_id]
    cards: list[Card] = []

    # Handoffs someone else reported that touch this person's work.
    my_tasks = {t.id for t in g.tasks_of_role(role.id)}
    for e in g.edges_of("hands_off_to"):
        if e.status != "one_side" or e.reported_by == person.id:
            continue
        reporter = g.people.get(e.reported_by)
        # Only the other side may confirm: the end the reporter's role does not
        # perform. If one role does both ends, a different person in that role.
        reporter_role = reporter.role_id if reporter else None
        other_ends = [x for x in (e.src, e.dst) if (g.role_of_task(x) or role).id != reporter_role]
        if other_ends:
            if not my_tasks.intersection(other_ends):
                continue
        elif person.role_id != reporter_role:
            continue
        who = reporter.name if reporter else "A colleague"
        dept = g.nodes[reporter.role_id].props.get("department", "") if reporter else ""
        src, dst = g.nodes[e.src], g.nodes[e.dst]
        cards.append(Card(
            key=f"confirm_handoff|{e.id}",
            kind="yesno",
            chip=" and ".join(dict.fromkeys([src.props.get("department", ""), dst.props.get("department", "")])),
            tag="Confirm",
            source=f"{who} in {dept} answered this." if dept else f"{who} answered this.",
            question=f"{who} says the work goes from “{src.name}” to “{dst.name}”.",
            hint="True for you?",
            records=f"confirms hands-off-to: {src.name} to {dst.name}",
            priority=100,
        ))

    for t in g.tasks_of_role(role.id):
        dept = t.props.get("department", "")
        about = f"About the task: {t.name}."
        if _yes(answers, f"confirm_performs|{t.id}") is False:
            continue  # they said it is not theirs: ask nothing more about it

        cards.append(Card(
            key=f"confirm_performs|{t.id}",
            kind="yesno",
            chip=dept,
            tag="From records",
            source=(f"The {t.props.get('system')} log shows this under your role last month."
                    if t.props.get("origin") == "event_log" else "Listed for your role in the written procedures."),
            question=f"You do “{t.name}”.",
            hint="Is that right?",
            records=f"performs: {role.name} to {t.name}",
            priority=90,
        ))

        if not g.handoffs_out(t.id) and not t.props.get("terminal"):
            others = [o for o in g.tasks() if o.id != t.id]
            others.sort(key=lambda o: (
                (g.role_of_task(o.id) or role).id == role.id,  # other teams first
                bool(g.handoffs_in(o.id)),                      # then tasks nothing feeds yet
                o.name,
            ))
            options = [
                {"value": o.id, "label": f"{o.name} ({(g.role_of_task(o.id) or role).name})"}
                for o in others[:HANDOFF_OPTION_LIMIT]
            ]
            options.append({"value": "end", "label": "It ends here"})
            cards.append(Card(
                key=f"handoff_next|{t.id}",
                kind="select",
                chip=dept,
                tag="Fill a gap",
                source="Nothing in the records shows where this goes next.",
                question=f"After “{t.name}”, where does the work go next?",
                hint="Pick one.",
                records=f"hands-off-to: {t.name} to the next task",
                priority=80,
                options=options,
            ))

        cards.append(Card(
            key=f"duration|{t.id}",
            kind="select",
            chip=dept,
            tag="Fill a gap",
            source="The records show how often this happens, not how long it takes.",
            question=f"How long does one “{t.name}” usually take you?",
            hint="Pick the closest.",
            records=f"time per run on {t.name}",
            priority=70,
            options=_opts(DURATION_OPTIONS),
        ))

        if t.props.get("runs_per_month") is None:
            cards.append(Card(
                key=f"frequency|{t.id}",
                kind="select",
                chip=dept,
                tag="Fill a gap",
                source="Nothing in the records shows how often this happens.",
                question=f"How often do you do “{t.name}”?",
                hint="Pick the closest.",
                records=f"frequency on {t.name}",
                priority=65,
                options=_opts(FREQUENCY_OPTIONS),
            ))

        cards.append(Card(
            key=f"exception|{t.id}",
            kind="yesno",
            chip=dept,
            tag="Last month",
            source=about,
            question=f"Did “{t.name}” fail or need rework in the last month?",
            hint="Think of a specific time, not what usually happens.",
            records=f"exception rate on {t.name}",
            priority=50,
        ))
        if _yes(answers, f"exception|{t.id}") is True:
            cards.append(Card(
                key=f"exception_cause|{t.id}",
                kind="select",
                chip=dept,
                tag="When it went wrong",
                source=f"You said “{t.name}” needed rework last month.",
                question="What caused it, that time?",
                hint="Pick the closest.",
                records=f"failure cause on {t.name}",
                priority=95,
                options=_opts(CAUSE_OPTIONS),
            ))

        for prop, question, label in RUBRIC:
            cards.append(Card(
                key=f"rubric|{t.id}|{prop}",
                kind="yesno",
                chip=dept,
                tag="About the task",
                source=about,
                question=f"For “{t.name}”: {question}",
                hint="Yes or no.",
                records=f"{label} on {t.name}",
                priority=40,
            ))

    cards = [c for c in cards if c.key not in answers]
    cards.sort(key=lambda c: (-c.priority, c.key))
    return cards


def next_card(session: Session, person: Person) -> Card | None:
    cards = build_cards(Graph(session), person, answers_of(session, person.id))
    return cards[0] if cards else None


# --- writers: one graph write each -------------------------------------------

def _majority(votes: dict[str, bool]) -> bool | None:
    yes = sum(1 for v in votes.values() if v)
    no = len(votes) - yes
    return None if yes == no else yes > no


def _write_confirm_performs(session, g, person, parts, value) -> str:
    task = g.nodes[parts[1]]
    edge = g.performs_edge(person.role_id, task.id)
    votes = {**edge.props.get("answers", {}), person.id: value}
    edge.props = {**edge.props, "answers": votes}
    edge.status = "confirmed" if any(votes.values()) else "disputed"
    if value:
        edge.confirmed_by = person.id
    return f"performs: {g.nodes[person.role_id].name} to {task.name} ({edge.status})"


def _write_handoff_next(session, g, person, parts, value) -> str:
    task = g.nodes[parts[1]]
    if value == "end":
        task.props = {**task.props, "terminal": True}
        return f"{task.name} ends the flow"
    session.add(Edge(type="hands_off_to", src=task.id, dst=value, props={}, source="answer",
                     status="one_side", reported_by=person.id))
    return f"hands-off-to: {task.name} to {g.nodes[value].name} (waiting on the other side)"


def _write_confirm_handoff(session, g, person, parts, value) -> str:
    edge = next(e for e in g.edges if e.id == int(parts[1]))
    edge.status = "confirmed" if value else "disputed"
    edge.confirmed_by = person.id if value else None
    if not value:
        edge.props = {**edge.props, "disputed_by": person.id}
    return f"hands-off-to: {g.nodes[edge.src].name} to {g.nodes[edge.dst].name} ({edge.status})"


def _write_duration(session, g, person, parts, value) -> str:
    task = g.nodes[parts[1]]
    votes = {**task.props.get("duration_answers", {}), person.id: float(value)}
    task.props = {**task.props, "duration_answers": votes, "minutes_per_run": round(mean(votes.values()), 1)}
    return f"time per run on {task.name}"


def _write_frequency(session, g, person, parts, value) -> str:
    task = g.nodes[parts[1]]
    task.props = {**task.props, "runs_per_month": float(value)}
    return f"frequency on {task.name}"


def _write_exception(session, g, person, parts, value) -> str:
    task = g.nodes[parts[1]]
    votes = {**task.props.get("exception_answers", {}), person.id: value}
    rate = round(sum(1 for v in votes.values() if v) / len(votes), 3)
    task.props = {**task.props, "exception_answers": votes, "exception_rate_reported": rate}
    return f"exception rate on {task.name}"


def _write_exception_cause(session, g, person, parts, value) -> str:
    task = g.nodes[parts[1]]
    causes = dict(task.props.get("exception_causes", {}))
    causes[value] = causes.get(value, 0) + 1
    task.props = {**task.props, "exception_causes": causes}
    return f"failure cause on {task.name}"


def _write_rubric(session, g, person, parts, value) -> str:
    task, prop = g.nodes[parts[1]], parts[2]
    all_votes = dict(task.props.get("rubric_answers", {}))
    votes = {**all_votes.get(prop, {}), person.id: value}
    all_votes[prop] = votes
    task.props = {**task.props, "rubric_answers": all_votes, prop: _majority(votes)}
    return f"{prop.replace('_', ' ')} on {task.name}"


WRITERS = {
    "confirm_performs": _write_confirm_performs,
    "handoff_next": _write_handoff_next,
    "confirm_handoff": _write_confirm_handoff,
    "duration": _write_duration,
    "frequency": _write_frequency,
    "exception": _write_exception,
    "exception_cause": _write_exception_cause,
    "rubric": _write_rubric,
}


def apply_answer(session: Session, person: Person, card_key: str, value, skip: bool = False) -> str:
    """Apply one answer. Only a card the feed would currently offer this person is accepted."""
    g = Graph(session)
    available = {c.key: c for c in build_cards(g, person, answers_of(session, person.id))}
    card = available.get(card_key)
    if card is None:
        raise CardNotAvailable(card_key)

    if skip:
        saved = "Skipped"
        stored = {"skip": True}
    else:
        if card.kind == "yesno":
            if not isinstance(value, bool):
                raise ValueError("this card needs true or false")
        elif value not in {o["value"] for o in card.options}:
            raise ValueError("not one of this card's options")
        parts = card_key.split("|")
        saved = WRITERS[parts[0]](session, g, person, parts, value)
        stored = {"value": value}

    session.add(Answer(person_id=person.id, card_key=card_key, value=stored))
    session.commit()
    return saved
