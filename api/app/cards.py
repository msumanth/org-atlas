"""The question feed: rules find a gap in the graph, a template words the card.

Promises this module keeps:

1. Every card writes exactly one edge or one property (see WRITERS). The
   exceptions are both about naming something new. Adding a task nobody had
   listed writes the task and the edge tying it to the person's role, because
   a task cannot exist here without someone who does it. And the first yes
   to a thing nobody has confirmed (something a task needs or produces)
   writes the thing along with the edge, for the same reason.
2. A handoff one person reports becomes a confirmation card for the other
   side. It is only "confirmed" when both agree. Two names are only treated
   as the same work when every team that does either one agrees.
3. The next card is the one that would settle the most (see `rank`), and a
   question enough colleagues have already agreed on is not asked again.
4. A timer card asks for a measurement, not an opinion: the person starts and
   stops a clock while doing the task. It can be put off until they next do
   that task, which no other card can.

No language model is involved. Card keys are "<rule>|<target id>[|<extra>]".
"""
import re
from dataclasses import asdict, dataclass, field
from itertools import combinations
from math import log10
from statistics import mean

from sqlalchemy.orm import Session

from . import analysis, signoff, similar, things
from .graph import Graph, answers_of
from .models import Answer, Edge, Node, Person
from .seed_import import slug
from .validation import VOLUME_BRACKETS
from .settings import approved_wording, suggested_pairs

HANDOFF_OPTION_LIMIT = 5
MAX_TASKS_ADDED_PER_PERSON = 5
MAX_PAIR_CARDS_PER_PERSON = 3
TASK_NAME_MIN, TASK_NAME_MAX = 3, 60
# A yes/no about a task is not asked again once this many colleagues agree and nobody disagrees.
SETTLED_BY = 2
# Timings one person is asked for per task, and the shortest and longest a single timing may be.
TIMINGS_PER_PERSON = 3
TIMER_MIN_MINUTES, TIMER_MAX_MINUTES = 0.1, 8 * 60

DURATION_OPTIONS = [("3", "Under 5 minutes"), ("10", "5 to 15 minutes"), ("30", "15 to 60 minutes"), ("90", "Over an hour")]
FREQUENCY_OPTIONS = [("21", "Every day"), ("4", "Every week"), ("1", "Every month"), ("0.25", "Less often")]
CAUSE_OPTIONS = [
    ("missing", "Information was missing"),
    ("wrong", "Information was wrong"),
    ("late", "It arrived late"),
    ("other", "Something else"),
]
NO_SYSTEM = "outside"
# property, question, what a "yes" means in words for the records line
RUBRIC = [
    ("structured_inputs", "does everything you need arrive in a system or a fixed form?", "structured inputs"),
    ("explicit_rules", "could the steps be written down as rules a new person could follow?", "explicit rules"),
    ("needs_judgment", "does it usually need a judgment call?", "judgment required"),
    ("sign_off_required", "does a named person have to sign it off, by policy or law?", "sign-off required"),
    ("error_tolerant", "if it is done wrong, is that easy to spot and undo?", "error tolerance"),
]

# Where each kind of card starts in the queue. Gaps between tiers are wider than
# the most the bonuses in `rank` can add, so a tier is never overtaken from below.
BASE = {
    "exception_cause": 300,   # a follow-up comes straight after the answer that raised it
    "confirm_handoff": 200,   # someone is waiting on this person
    "confirm_performs": 150,
    "missing_task": 140,      # find missing work early, while there is time to ask about it
    "merge": 130,
    "handoff_next": 110,
    "system": 100,
    "duration": 40,           # the "inputs" tier: ordered among themselves by `rank`
    "frequency": 40,
    "rubric": 40,
    "exception": 40,
    # What an agent would need to know: asked once the flow and the scoring inputs are in,
    # and sooner (see `rank`) for a task that is already recommended for automation.
    "needs": 30,
    "produces": 30,
    "name_need": 30,
    "name_output": 30,
    "same_thing": 30,
    "signoff_confirm": 180,  # someone is waiting on this yes or no, as with a handoff
    "signoff_who": 30,
    "signoff_limit": 30,
    "signoff_amount": 30,
    "signoff_above": 30,
    "waits": 30,
    "answers_for_confirm": 180,
    "answers_for": 30,
    "volume_check": 20,       # a cross-check against the log, once the inputs are in
    "pairwise": 10,
    "timed": 5,               # last: it can only be answered while doing the task
}


class CardNotAvailable(Exception):
    pass


@dataclass
class Card:
    key: str
    kind: str  # "yesno", "select", "pair" (two options, pick one), "text", "number" or "timer" (start and stop a clock)
    chip: str
    tag: str
    source: str
    question: str
    hint: str
    records: str
    priority: float = 0
    why: str = ""  # shown to the person: why this card, now
    options: list[dict] = field(default_factory=list)
    none_label: str = ""  # text cards: the button that means "nothing to add"
    placeholder: str = ""  # text and number cards: the example shown in the empty box
    max_length: int = 0

    def public(self) -> dict:
        data = asdict(self)
        data.pop("priority")
        return data


def _opts(pairs) -> list[dict]:
    return [{"value": v, "label": label} for v, label in pairs]


def _disowned(g: Graph, role: Node, person: Person, answers: dict, task: Node) -> bool:
    """This person has said the task is not theirs, so nothing more is asked about it."""
    performs = g.performs_edge(role.id, task.id)
    said = (performs.props.get("answers", {}) if performs else {}).get(person.id)
    return said is False or _value(answers, f"confirm_performs|{task.id}") is False


def _value(answers: dict, key: str):
    value = answers.get(key)
    return None if value is None or value.get("skip") else value.get("value")


def _settled(votes: dict, person_id: str) -> bool:
    others = [v for pid, v in votes.items() if pid != person_id]
    return len(others) >= SETTLED_BY and len(set(others)) == 1


def rank(g: Graph, card: Card, task: Node | None, votes: dict | None = None,
         ready_for: str | None = None) -> tuple[float, str]:
    """How much answering this card would settle, and a line saying why.

    On top of the card type's starting point:
      +20  the answer is one of the things still missing before the task can get a recommendation
      +2   per task downstream of this one (up to 10): mistakes here travel further
      +0-5 by how often the task happens
      +15  colleagues have answered this differently, so this answer breaks a tie
      +20  (`ready_for`) the task already has a recommendation, and this is one of the facts an
           agent would need before it could take the task on
    """
    rule = card.key.split("|")[0]
    points = float(BASE[rule])
    why = ""
    if task is None:
        return points, why
    props = g.props(task.id)

    blocking = {
        "duration": analysis.time_evidence(props)["minutes"] is None,
        "frequency": props.get("runs_per_month") is None,
        "rubric": sum(1 for k, _, _ in RUBRIC if props.get(k) is not None) < analysis.A.MIN_RUBRIC_ANSWERS,
    }.get(rule, False)
    if blocking:
        points += 20
        why = f"Needed before “{task.name}” can get a recommendation."
    if ready_for:
        points += 20
        why = f"“{ready_for}” is recommended for automation, and this is needed before an agent could take it on."
    points += min(len(g.downstream(task.id)), 5) * 2
    runs = props.get("runs_per_month")
    if runs:
        points += min(5.0, max(0.0, log10(runs) * 2))
    if votes and len(set(votes.values())) > 1:
        points += 15
        why = "Your colleagues answered this differently."
    return points, why


def build_cards(g: Graph, person: Person, answers: dict[str, dict],
                wording: dict[str, dict] | None = None, ai_pairs: set[frozenset[str]] | None = None) -> list[Card]:
    """`wording`: approved rewordings by card key. `ai_pairs`: extra same-work pairs to ask about."""
    role = g.nodes[person.role_id]
    my_tasks = g.tasks_of_role(role.id)
    mine = {t.id for t in my_tasks}
    cards: list[Card] = []

    def add(card: Card, task: Node | None = None, votes: dict | None = None, ready: bool = False) -> None:
        card.priority, why = rank(g, card, task, votes, task.name if ready and task and task.id in recommended() else None)
        card.why = why or card.why
        cards.append(card)

    worth: set[str] | None = None

    def recommended() -> set[str]:
        """This person's tasks that already have a recommendation to automate. Worked out once, and only if asked."""
        nonlocal worth
        if worth is None:
            worth = {t.id for t in my_tasks
                     if analysis.analyse_task(g, t)["recommendation"]["option"] in ("full", "assist")}
        return worth

    # --- handoffs someone else reported that touch this person's work ------------
    for h in g.handoffs():
        e = h.edge
        if e.status != "one_side" or e.reported_by == person.id:
            continue
        reporter = g.people.get(e.reported_by)
        # Only the other side may confirm: the end the reporter's role does not
        # perform. If one role does both ends, a different person in that role.
        reporter_role = reporter.role_id if reporter else None
        other_ends = [x for x in (h.src, h.dst) if (g.role_of_task(x) or role).id != reporter_role]
        if other_ends:
            if not mine.intersection(other_ends):
                continue
        elif person.role_id != reporter_role:
            continue
        who = reporter.name if reporter else "A colleague"
        dept = g.nodes[reporter.role_id].props.get("department", "") if reporter else ""
        src, dst = g.nodes[h.src], g.nodes[h.dst]
        add(Card(
            key=f"confirm_handoff|{e.id}",
            kind="yesno",
            chip=" and ".join(dict.fromkeys([g.props(h.src).get("department", ""), g.props(h.dst).get("department", "")])),
            tag="Confirm",
            source=f"{who} in {dept} answered this." if dept else f"{who} answered this.",
            question=f"{who} says the work goes from “{src.name}” to “{dst.name}”.",
            hint="True for you?",
            records=f"confirms hands-off-to: {src.name} to {dst.name}",
        ))

    # --- two names that look like the same work ------------------------------------
    for a, b in combinations(g.tasks(), 2):
        if a.id not in mine and b.id not in mine:
            continue
        look_alike = similar.score(a.name, b.name) >= similar.ASK_FROM
        if not look_alike and frozenset((a.id, b.id)) not in (ai_pairs or ()):
            continue
        if any(h.status != "disputed" and {h.src, h.dst} == {a.id, b.id} for h in g.handoffs()):
            continue  # one feeds the other: two steps, not two names
        first, second = sorted((a.id, b.id))
        edge = next((e for e in g.edges_of("same_as") if (e.src, e.dst) == (first, second)), None)
        if edge and edge.status == "disputed":
            continue  # someone has already said these are different
        add(Card(
            key=f"merge|{first}|{second}",
            kind="yesno",
            chip=g.props(a.id).get("department", ""),
            tag="Same thing?",
            source="These two names look alike." if look_alike
            else "A language model thought these two might be the same work.",
            question=f"Are “{a.name}” and “{b.name}” the same piece of work?",
            hint="Yes if they are two names for one thing. No if they are different jobs.",
            records=f"same-as: {a.name} and {b.name}",
        ))

    # --- about each task this person's role does -------------------------------------
    for t in my_tasks:
        props = g.props(t.id)
        dept = props.get("department", "")
        about = f"About the task: {t.name}."
        performs = g.performs_edge(role.id, t.id)
        said = (performs.props.get("answers", {}) if performs else {}).get(person.id)
        if said is False or _value(answers, f"confirm_performs|{t.id}") is False:
            continue  # they said it is not theirs: ask nothing more about it

        if said is None:
            # Where the claim that this role does the task came from: a record, or a colleague.
            from_record = performs is not None and performs.source == "record"
            origin = props.get("origin") if from_record else "reported"
            source = {
                "event_log": f"The {props.get('system')} log shows this under your role last month.",
                "sop": "Listed for your role in the written procedures.",
            }.get(origin, "A colleague in your role said your role does this.")
            add(Card(
                key=f"confirm_performs|{t.id}",
                kind="yesno",
                chip=dept,
                tag="From records" if origin in ("event_log", "sop") else "Added by a colleague",
                source=source,
                question=f"You do “{t.name}”.",
                hint="Is that right?",
                records=f"performs: {role.name} to {t.name}",
            ), t)

        if not g.handoffs_out(t.id) and not props.get("terminal"):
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
            add(Card(
                key=f"handoff_next|{t.id}",
                kind="select",
                chip=dept,
                tag="Fill a gap",
                source="Nothing in the records shows where this goes next.",
                question=f"After “{t.name}”, where does the work go next?",
                hint="Pick one.",
                records=f"hands-off-to: {t.name} to the next task",
                options=options,
            ), t)

        if props.get("system") is None:
            systems = sorted(n.name for n in g.nodes.values() if n.type == "system")
            add(Card(
                key=f"system|{t.id}",
                kind="select",
                chip=dept,
                tag="Fill a gap",
                source="This task was added by a person, so no record says where it is done.",
                question=f"Where do you do “{t.name}”?",
                hint="Pick one.",
                records=f"system on {t.name}",
                options=_opts([(name, name) for name in systems] + [(NO_SYSTEM, "Outside any system")]),
            ), t)

        add(Card(
            key=f"duration|{t.id}",
            kind="select",
            chip=dept,
            tag="Fill a gap",
            source="The records show how often this happens, not how long it takes.",
            question=f"How long does one “{t.name}” usually take you?",
            hint="Pick the closest.",
            records=f"time per run on {t.name}",
            options=_opts(DURATION_OPTIONS),
        ), t, props.get("duration_answers"))

        if props.get("runs_per_month") is None:
            add(Card(
                key=f"frequency|{t.id}",
                kind="select",
                chip=dept,
                tag="Fill a gap",
                source="Nothing in the records shows how often this happens.",
                question=f"How often do you do “{t.name}”?",
                hint="Pick the closest.",
                records=f"frequency on {t.name}",
                options=_opts(FREQUENCY_OPTIONS),
            ), t)

        add(Card(
            key=f"exception|{t.id}",
            kind="yesno",
            chip=dept,
            tag="Last month",
            source=about,
            question=f"Did “{t.name}” fail or need rework in the last month?",
            hint="Think of a specific time, not what usually happens.",
            records=f"exception rate on {t.name}",
        ), t)
        if _value(answers, f"exception|{t.id}") is True:
            add(Card(
                key=f"exception_cause|{t.id}",
                kind="select",
                chip=dept,
                tag="When it went wrong",
                source=f"You said “{t.name}” needed rework last month.",
                question="What caused it, that time?",
                hint="Pick the closest.",
                records=f"failure cause on {t.name}",
                options=_opts(CAUSE_OPTIONS),
            ), t)

        for prop, question, label in RUBRIC:
            votes = props.get("rubric_answers", {}).get(prop, {})
            if _settled(votes, person.id):
                continue  # enough colleagues already agree; another yes would settle nothing
            add(Card(
                key=f"rubric|{t.id}|{prop}",
                kind="yesno",
                chip=dept,
                tag="About the task",
                source=about,
                question=f"For “{t.name}”: {question}",
                hint="Yes or no.",
                records=f"{label} on {t.name}",
            ), t, votes)

    # --- what each task needs and produces ------------------------------------------------
    for t in my_tasks:
        if _disowned(g, role, person, answers, t):
            continue
        dept = g.props(t.id).get("department", "")
        for rel, rule in things.RELATIONS.items():
            shown, waiting = 0, False
            for thing, name, why_suggested in things.suggest(g, t.id, rel):
                key = f"{rule}|{t.id}|{thing}"
                votes = things.votes(g, rel, t.id, thing)
                if key in answers or person.id in votes or _settled(votes, person.id):
                    continue
                if shown == things.MAX_OPEN_SUGGESTIONS:
                    waiting = True  # more to ask, a couple at a time
                    break
                shown += 1
                add(Card(
                    key=key,
                    kind="yesno",
                    chip=dept,
                    tag="What it needs" if rel == "requires" else "What it produces",
                    source=why_suggested,
                    question=f"Do you need “{name}” before you can start “{t.name}”?" if rel == "requires"
                    else f"When “{t.name}” is done, is there a new or changed “{name}”?",
                    hint="Yes or no.",
                    records=f"{rel}: {t.name} and {name}",
                ), t, votes, ready=True)
            if not shown and not waiting and not things.stands(g, t.id, rel):
                # Every suggestion has been answered and nothing stands: only now ask them to type.
                add(Card(
                    key=f"name_need|{t.id}" if rel == "requires" else f"name_output|{t.id}",
                    kind="text",
                    chip=dept,
                    tag="What it needs" if rel == "requires" else "What it produces",
                    source="Nothing we suggested fits, so this is the one to put in your own words.",
                    question=f"Name one thing you need before you can start “{t.name}”." if rel == "requires"
                    else f"Name one thing that is new or changed when “{t.name}” is done.",
                    hint="A few words, the way you would say it to a colleague: “invoice”, “signed contract”.",
                    records=f"{rel}: a thing for {t.name}",
                    none_label="Nothing else",
                    placeholder="For example: invoice",
                    max_length=things.NAME_MAX,
                ), t, ready=True)

    # --- sign-offs: who gives them, up to what amount, and what waits for them ---------------
    for d in signoff.decisions(g):
        t = signoff.task_of(g, d)
        dept = g.props(t.id).get("department", "")
        approvers = signoff.role_edges(g, "approves", d.id)
        if t.id in mine and not _disowned(g, role, person, answers, t) \
                and not any(e.status in ("one_side", "confirmed") for e in approvers):
            add(Card(
                key=f"signoff_who|{d.id}",
                kind="select",
                chip=dept,
                tag="Sign-off",
                source=f"People who do “{t.name}” say it has to be signed off.",
                question=f"Who signs off “{t.name}”?",
                hint="Pick the role, not the person. Skip it if no one role does.",
                records=f"approves: a role and {t.name}",
                options=signoff.role_options(g, role, t.id),
            ), t, ready=True)
        for e in approvers:
            if e.src != role.id:
                continue
            mine_said = person.id in e.props.get("answers", {})
            if e.status == "one_side" and not mine_said:
                add(Card(
                    key=f"signoff_confirm|{d.id}|{role.id}",
                    kind="yesno",
                    chip=role.props.get("department", ""),
                    tag="Confirm a sign-off",
                    source=f"Someone who does “{t.name}” named your role.",
                    question=f"Your role, {role.name}, signs off “{t.name}”. Is that right?",
                    hint="Yes if someone in your role may give that sign-off today. No if not.",
                    records=f"approves: {role.name} and {t.name}",
                ))
            if e.status != "confirmed":
                continue
            limit_said = e.props.get("limit_answers", {})
            if person.id not in limit_said and not _settled(limit_said, person.id):
                add(Card(
                    key=f"signoff_limit|{d.id}|{role.id}",
                    kind="yesno",
                    chip=role.props.get("department", ""),
                    tag="Sign-off",
                    source=f"Your role signs off “{t.name}”.",
                    question=f"Is there an amount above which you may not sign off “{t.name}”?",
                    hint="Yes if there is a set limit. No if you may sign off any amount.",
                    records=f"limit: {role.name} on {t.name}",
                ), t, limit_said, ready=True)
            if limit_said.get(person.id) is True:
                add(Card(
                    key=f"signoff_amount|{d.id}|{role.id}",
                    kind="number",
                    chip=role.props.get("department", ""),
                    tag="Sign-off",
                    source=f"You said there is a limit on what you may sign off for “{t.name}”.",
                    question="What is that amount?",
                    hint="The exact figure, numbers only.",
                    placeholder="For example: 10000",
                    records=f"limit amount: {role.name} on {t.name}",
                ), t, ready=True)
                # The amount first (given or skipped), then who signs off above it.
                if f"signoff_amount|{d.id}|{role.id}" in answers \
                        and not any(o.props.get("above") == role.id for o in approvers):
                    add(Card(
                        key=f"signoff_above|{d.id}|{role.id}",
                        kind="select",
                        chip=role.props.get("department", ""),
                        tag="Sign-off",
                        source=f"You said there is a limit on what you may sign off for “{t.name}”.",
                        question=f"Who signs off “{t.name}” above your limit?",
                        hint="Pick the role, not the person. Skip it if nobody may.",
                        records=f"approves above the limit: a role and {t.name}",
                        options=signoff.role_options(g, role, t.id, leave_out={role.id}),
                    ), t, ready=True)
        for h in g.handoffs_out(t.id):
            nxt = g.nodes[h.dst]
            if h.status == "disputed" or nxt.id not in mine or nxt.id == t.id or _disowned(g, role, person, answers, nxt):
                continue
            votes = things.votes(g, "gates", nxt.id, d.id)
            if person.id in votes or _settled(votes, person.id):
                continue
            add(Card(
                key=f"waits|{d.id}|{nxt.id}",
                kind="yesno",
                chip=g.props(nxt.id).get("department", ""),
                tag="Sign-off",
                source=f"“{t.name}” comes before your work, and it has to be signed off.",
                question=f"Does “{nxt.name}” have to wait until “{t.name}” is signed off?",
                hint="Yes if you may not start without that sign-off. No if you can start anyway.",
                records=f"gates: sign-off on {t.name} and {nxt.name}",
            ), nxt, votes, ready=True)

    # --- who answers for each task, as things are today -----------------------------------
    for t in my_tasks:
        if _disowned(g, role, person, answers, t):
            continue
        named = [e for e in g.edges_of("accountable_for") if e.dst in g.members(t.id)]
        if not any(e.status in ("one_side", "confirmed") for e in named):
            add(Card(
                key=f"answers_for|{t.id}",
                kind="select",
                chip=g.props(t.id).get("department", ""),
                tag="Who answers for it",
                source="Someone has to answer for the work, whoever or whatever does it.",
                question=f"Who answers for “{t.name}” if it goes wrong?",
                hint="Pick the role that answers for it today, not the person.",
                records=f"accountable for: a role and {t.name}",
                options=signoff.role_options(g, role, t.id),
            ), t, ready=True)
    for e in g.edges_of("accountable_for"):
        if e.src == role.id and e.status == "one_side" and person.id not in e.props.get("answers", {}):
            t = g.nodes[g.canon(e.dst)]
            add(Card(
                key=f"answers_for_confirm|{e.dst}|{role.id}",
                kind="yesno",
                chip=role.props.get("department", ""),
                tag="Confirm who answers for it",
                source=f"Someone who does “{t.name}” named your role.",
                question=f"Your role, {role.name}, answers for “{t.name}” if it goes wrong. Is that right?",
                hint="Yes if that is how it is today. No if another role answers for it.",
                records=f"accountable for: {role.name} and {t.name}",
            ))

    # --- two names that may be one thing ---------------------------------------------------
    for a, b in things.look_alike_pairs(g):
        if person.id not in things.touching(g, {a.id, b.id}):
            continue
        edge = next((e for e in g.edges_of("same_as") if (e.src, e.dst) == (a.id, b.id)), None)
        if edge and (edge.status == "disputed" or person.id in edge.props.get("answers", {})):
            continue  # someone has already said these are different, or this person has answered
        add(Card(
            key=f"same_thing|{a.id}|{b.id}",
            kind="yesno",
            chip=role.props.get("department", ""),
            tag="Same thing?",
            source="These two names came up for things your work touches.",
            question=f"Are “{a.name}” and “{b.name}” the same thing?",
            hint="Yes if they are two names for one thing. No if they are different things.",
            records=f"same-as: {a.name} and {b.name}",
        ))

    # --- stated volume, to hold against this person's own logged volume -----------------
    for t in my_tasks:
        if person.id in (g.props(t.id).get("runs_by_person") or {}):
            add(Card(
                key=f"volume_check|{t.id}",
                kind="select",
                chip=g.props(t.id).get("department", ""),
                tag="Check against records",
                source="Your answer is compared with what the system log shows, to see how far answers can be trusted.",
                question=f"About how often do you do “{t.name}”?",
                hint="Pick the closest.",
                records=f"stated volume on {t.name}",
                options=_opts([(value, label) for value, label, _, _ in VOLUME_BRACKETS]),
            ))

    # --- time it: a real timing, wherever the log cannot say how long a task takes -------
    for t in my_tasks:
        props = g.props(t.id)
        if analysis.time_evidence(props)["logged"] is not None or _value(answers, f"duration|{t.id}") is None:
            continue  # the log already measures it, or there is no estimate yet to hold a timing against
        taken = len((props.get("timed_samples") or {}).get(person.id, []))
        if taken < TIMINGS_PER_PERSON:
            add(Card(
                key=f"timed|{t.id}|{taken}",
                kind="timer",
                chip=props.get("department", ""),
                tag="Time it",
                source="No record shows how long this takes, so a few real timings are the check on everyone's estimate.",
                question=f"Next time you do “{t.name}”, time it.",
                hint="Tap start when you begin and stop when you finish. Not doing it now? Leave it for later.",
                records=f"one timed run of {t.name}",
                why=f"Timing {taken + 1} of {TIMINGS_PER_PERSON}." if taken else "",
            ))

    # --- which of two takes longer: only where this person's own answers cannot tell ----
    timed = [(t, _value(answers, f"duration|{t.id}")) for t in my_tasks]
    same_bucket = [(a, b) for (a, da), (b, db) in combinations(timed, 2) if da is not None and da == db]
    asked = sum(1 for k in answers if k.startswith("pairwise|"))
    for a, b in same_bucket[: max(0, MAX_PAIR_CARDS_PER_PERSON - asked)]:
        first, second = sorted((a.id, b.id))
        add(Card(
            key=f"pairwise|{first}|{second}",
            kind="pair",
            chip=g.props(a.id).get("department", ""),
            tag="Compare",
            source="You gave these two the same time.",
            question="Which usually takes longer?",
            hint="Pick one.",
            records=f"which is longer: {a.name} or {b.name}",
            options=_opts([(a.id, a.name), (b.id, b.name)]),
        ))

    # --- work nobody has listed -----------------------------------------------------
    added = sum(1 for k, v in answers.items() if k.startswith("missing_task|") and v.get("value"))
    if added < MAX_TASKS_ADDED_PER_PERSON:
        add(Card(
            key=f"missing_task|{added}",
            kind="text",
            chip=role.props.get("department", ""),
            tag="Anything missing?",
            source="The records only show work that leaves a trace in a system.",
            question="Is there something you do in this process that we have not asked about?" if added == 0
            else "Anything else you do that we have not asked about?",
            hint="Name it in a few words, the way you would say it to a colleague.",
            records="a new task for your role",
            none_label="Nothing missing",
            max_length=TASK_NAME_MAX,
        ))

    for card in cards:
        # An approved rewording replaces the question only while the template still reads as it
        # did when the rewording was approved. What the answer records never changes.
        entry = (wording or {}).get(card.key)
        if entry and entry.get("original") == card.question:
            card.question = entry["text"]

    cards = [c for c in cards if c.key not in answers]
    cards.sort(key=lambda c: (-c.priority, c.key))
    return cards


def deck_for(session: Session, g: Graph, person: Person) -> list[Card]:
    return build_cards(g, person, answers_of(session, person.id), approved_wording(session), suggested_pairs(session))


def next_card(session: Session, person: Person, later: set[str] = frozenset(),
              timing: str | None = None) -> tuple[Card | None, int]:
    """The card to show, and how many timer cards are waiting for later.

    `later`: timer cards this person has put off for now. Only timer cards can be put off.
    `timing`: a timer card whose clock is running on their device, which stays in front until stopped.
    """
    cards = deck_for(session, Graph(session), person)
    running = next((c for c in cards if c.kind == "timer" and c.key == timing), None)
    if running:
        return running, 0
    put_off = [c for c in cards if c.kind == "timer" and c.key in later]
    rest = [c for c in cards if c not in put_off]
    return (rest[0] if rest else None), len(put_off)


# --- writers: one graph write each -------------------------------------------

def _majority(votes: dict[str, bool]) -> bool | None:
    yes = sum(1 for v in votes.values() if v)
    no = len(votes) - yes
    return None if yes == no else yes > no


def same_as_status(g: Graph, first: str, second: str, votes: dict[str, bool]) -> str:
    """The same work only when every team that does either one has said yes, and nobody has said no."""
    teams = {r.id for t in (first, second) for r in g.roles_of_task(t)}
    said_yes = {g.people[pid].role_id for pid, v in votes.items() if v and pid in g.people}
    if not all(votes.values()):
        return "disputed"
    return "confirmed" if teams <= said_yes else "one_side"


def longer_than_status(first: str, second: str, votes: dict[str, str]) -> tuple[str, str]:
    for_first = sum(1 for v in votes.values() if v == first)
    for_second = len(votes) - for_first
    return ("disputed" if for_first == for_second else "confirmed"), (first if for_first >= for_second else second)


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


def _write_timed(session, g, person, parts, value) -> str:
    task = g.nodes[parts[1]]
    samples = dict(task.props.get("timed_samples", {}))
    samples[person.id] = [*samples.get(person.id, []), float(value)]
    task.props = {**task.props, "timed_samples": samples}
    return f"a timed run of {task.name}: {_minutes_words(float(value))}"


def _minutes_words(minutes: float) -> str:
    if minutes < 1:
        return f"{round(minutes * 60)} seconds"
    return f"{minutes:.1f} minutes".replace(".0 ", " ")


def _write_frequency(session, g, person, parts, value) -> str:
    task = g.nodes[parts[1]]
    task.props = {**task.props, "runs_per_month": float(value)}
    return f"frequency on {task.name}"


def _write_volume_check(session, g, person, parts, value) -> str:
    task = g.nodes[parts[1]]
    votes = {**task.props.get("volume_answers", {}), person.id: int(value)}
    task.props = {**task.props, "volume_answers": votes}
    return f"stated volume on {task.name}"


def _write_system(session, g, person, parts, value) -> str:
    task = g.nodes[parts[1]]
    outside = value == NO_SYSTEM
    task.props = {**task.props, "system": "Outside any system" if outside else value, "outside_system": outside}
    return f"system on {task.name}"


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
    if prop == "sign_off_required":
        signoff.sync(session, g)  # a Decision stands beside the task exactly while this is settled as yes
    return f"{prop.replace('_', ' ')} on {task.name}"


def _write_merge(session, g, person, parts, value) -> str:
    first, second = parts[1], parts[2]
    edge = next((e for e in g.edges_of("same_as") if (e.src, e.dst) == (first, second)), None)
    if edge is None:
        edge = Edge(type="same_as", src=first, dst=second, props={}, source="answer", status="one_side",
                    reported_by=person.id)
        session.add(edge)
    votes = {**edge.props.get("answers", {}), person.id: value}
    edge.props = {**edge.props, "answers": votes}
    edge.status = same_as_status(g, first, second, votes)
    if edge.status == "confirmed":
        edge.confirmed_by = person.id
        session.flush()
        signoff.sync(session, Graph(session))  # two names, one task now: one sign-off between them
    wording = {"confirmed": "now shown as one", "disputed": "kept apart", "one_side": "waiting on the other team"}
    return f"same-as: {g.nodes[first].name} and {g.nodes[second].name} ({wording[edge.status]})"


def _write_pairwise(session, g, person, parts, value) -> str:
    first, second = parts[1], parts[2]
    edge = next((e for e in g.edges_of("longer_than") if (e.src, e.dst) == (first, second)), None)
    if edge is None:
        edge = Edge(type="longer_than", src=first, dst=second, props={}, source="answer", status="one_side",
                    reported_by=person.id)
        session.add(edge)
    votes = {**edge.props.get("answers", {}), person.id: value}
    edge.status, longer = longer_than_status(first, second, votes)
    edge.props = {**edge.props, "answers": votes, "longer": longer}
    return f"which is longer: {g.nodes[value].name}"


def _write_thing(session, g, person, parts, value) -> str:
    rel = "requires" if parts[0] == "needs" else "produces"
    task = g.nodes[parts[1]]
    name = next((n for tid, n, _ in things.suggest(g, task.id, rel) if tid == parts[2]), parts[2])
    edge = things.cast(session, g, person, rel, task.id, parts[2], value, name=name)
    link = "needs" if rel == "requires" else "produces"
    return f"{rel}: {task.name} {link} {name} ({edge.status if edge else 'not so'})"


def _write_named_thing(session, g, person, parts, value) -> str:
    rel = "requires" if parts[0] == "name_need" else "produces"
    task = g.nodes[parts[1]]
    known = things.existing(g, value)
    thing = things.same(g).get(known.id, known.id) if known else things.thing_id(value)
    name = g.nodes[thing].name if thing in g.nodes else value
    things.cast(session, g, person, rel, task.id, thing, True, name=name, origin="reported")
    return f"{rel}: {task.name} {'needs' if rel == 'requires' else 'produces'} {name}"


def _write_same_thing(session, g, person, parts, value) -> str:
    first, second = parts[1], parts[2]
    edge = next((e for e in g.edges_of("same_as") if (e.src, e.dst) == (first, second)), None)
    if edge is None:
        edge = Edge(type="same_as", src=first, dst=second, props={}, source="answer", status="one_side",
                    reported_by=person.id)
        session.add(edge)
    votes = {**edge.props.get("answers", {}), person.id: value}
    edge.props = {**edge.props, "answers": votes}
    edge.status = things.same_thing_status(g, first, second, votes)
    if edge.status == "confirmed":
        edge.confirmed_by = person.id
    wording = {"confirmed": "now shown as one", "disputed": "kept apart", "one_side": "waiting on a colleague"}
    return f"same-as: {g.nodes[first].name} and {g.nodes[second].name} ({wording[edge.status]})"


def _write_signoff_who(session, g, person, parts, value) -> str:
    signoff.name_role(session, g, person, "approves", value, parts[1])
    return f"who signs off {signoff.task_of(g, g.nodes[parts[1]]).name}"


def _write_signoff_confirm(session, g, person, parts, value) -> str:
    signoff.answer_role(session, g, person, "approves", parts[2], parts[1], value)
    return f"who signs off {signoff.task_of(g, g.nodes[parts[1]]).name}"


def _write_signoff_limit(session, g, person, parts, value) -> str:
    signoff.say_limit(g, person, parts[2], parts[1], value)
    return f"limit on signing off {signoff.task_of(g, g.nodes[parts[1]]).name}"


def _write_signoff_amount(session, g, person, parts, value) -> str:
    signoff.say_amount(g, person, parts[2], parts[1], value)
    # The figure is said back, so a slip of the finger is seen at once.
    return f"a limit of {value:,} on signing off {signoff.task_of(g, g.nodes[parts[1]]).name}"


def _write_signoff_above(session, g, person, parts, value) -> str:
    signoff.name_role(session, g, person, "approves", value, parts[1], above=parts[2])
    return f"who signs off {signoff.task_of(g, g.nodes[parts[1]]).name} above the limit"


def _write_waits(session, g, person, parts, value) -> str:
    things.cast(session, g, person, "gates", parts[2], parts[1], value)
    return f"whether {g.nodes[parts[2]].name} waits for a sign-off"


def _write_answers_for(session, g, person, parts, value) -> str:
    signoff.name_role(session, g, person, "accountable_for", value, parts[1])
    return f"who answers for {g.nodes[parts[1]].name}"


def _write_answers_for_confirm(session, g, person, parts, value) -> str:
    signoff.answer_role(session, g, person, "accountable_for", parts[2], parts[1], value)
    return f"who answers for {g.nodes[parts[1]].name}"


def _write_missing_task(session, g, person, parts, value) -> str:
    role = g.nodes[person.role_id]
    task_id = slug("task", value)
    session.add(Node(id=task_id, type="task", name=value, props={
        "department": role.props.get("department"),
        "origin": "reported",
        "reported_by": person.id,
        "system": None,
    }))
    session.flush()
    session.add(Edge(type="performs", src=role.id, dst=task_id, props={"answers": {person.id: True}},
                     source="answer", status="confirmed", reported_by=person.id, confirmed_by=person.id))
    return f"new task for {role.name}: {value}"


WRITERS = {
    "confirm_performs": _write_confirm_performs,
    "handoff_next": _write_handoff_next,
    "confirm_handoff": _write_confirm_handoff,
    "duration": _write_duration,
    "timed": _write_timed,
    "frequency": _write_frequency,
    "system": _write_system,
    "volume_check": _write_volume_check,
    "exception": _write_exception,
    "exception_cause": _write_exception_cause,
    "rubric": _write_rubric,
    "merge": _write_merge,
    "pairwise": _write_pairwise,
    "missing_task": _write_missing_task,
    "needs": _write_thing,
    "produces": _write_thing,
    "name_need": _write_named_thing,
    "name_output": _write_named_thing,
    "same_thing": _write_same_thing,
    "signoff_who": _write_signoff_who,
    "signoff_confirm": _write_signoff_confirm,
    "signoff_limit": _write_signoff_limit,
    "signoff_amount": _write_signoff_amount,
    "signoff_above": _write_signoff_above,
    "waits": _write_waits,
    "answers_for": _write_answers_for,
    "answers_for_confirm": _write_answers_for_confirm,
}


def _clean_task_name(g: Graph, person: Person, raw: str) -> str:
    name = re.sub(r"\s+", " ", raw).strip().rstrip(".")
    if not TASK_NAME_MIN <= len(name) <= TASK_NAME_MAX:
        raise ValueError(f"Use between {TASK_NAME_MIN} and {TASK_NAME_MAX} characters.")
    if slug("task", name) == "task:":
        raise ValueError("Use letters or numbers in the name.")
    for existing in g.nodes.values():
        if existing.type == "task" and (existing.name.lower() == name.lower() or existing.id == slug("task", name)):
            holder = g.role_of_task(existing.id)
            if holder and holder.id == person.role_id:
                raise ValueError(f"“{existing.name}” is already on your list.")
            who = holder.name if holder else "another team"
            raise ValueError(f"“{existing.name}” is already listed for {who}. If you do part of it, name your part.")
    return name[0].upper() + name[1:]


def apply_answer(session: Session, person: Person, card_key: str, value, skip: bool = False) -> str:
    """Apply one answer. Only a card the feed would currently offer this person is accepted."""
    g = Graph(session)
    available = {c.key: c for c in deck_for(session, g, person)}
    card = available.get(card_key)
    if card is None:
        raise CardNotAvailable(card_key)

    parts = card_key.split("|")
    if skip:
        saved, stored = "Skipped", {"skip": True}
    elif card.kind == "text" and value is None:
        saved, stored = "Nothing to add", {"value": None}
    else:
        if card.kind == "yesno":
            if not isinstance(value, bool):
                raise ValueError("this card needs true or false")
        elif card.kind == "text":
            if not isinstance(value, str):
                raise ValueError("this card needs some text")
            value = _clean_task_name(g, person, value) if parts[0] == "missing_task" else things.clean_name(value)
        elif card.kind == "number":
            value = signoff.clean_amount(value)
        elif card.kind == "timer":
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ValueError("this card needs a time in minutes")
            if value < TIMER_MIN_MINUTES:
                raise ValueError("That was only a few seconds. Start the timer when you begin the task.")
            if value > TIMER_MAX_MINUTES:
                raise ValueError("That ran for over 8 hours, so it was probably left running. Time it again.")
            value = round(float(value), 2)  # to the nearest second or so: short tasks need it
        elif value not in {o["value"] for o in card.options}:
            raise ValueError("not one of this card's options")
        saved = WRITERS[parts[0]](session, g, person, parts, value)
        stored = {"value": value}

    session.add(Answer(person_id=person.id, card_key=card_key, value=stored))
    session.commit()
    return saved
