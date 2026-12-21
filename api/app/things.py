"""Things a task needs or produces (Artifact nodes), and how fresh a fact is.

Three rules this module keeps:

1. A thing is suggested from what is already known (the task's own name, what
   the tasks next to it need or produce, what a colleague typed) and settled by
   the people who do the task. Typing a name is the fallback.
2. Votes live on the edge they are about. An edge exists only while somebody
   says yes: a suggestion everyone declines leaves no edge, and the declines
   are kept on the task so it is not asked again.
3. Two names for one thing are folded on read, never rewritten, exactly as
   two names for one task are (graph.py).

The same vote mechanics carry the `gates` edge (does this task wait for that
sign-off), which is asked of the people who do the waiting task.
"""
import re
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from . import similar
from .graph import STATUS_RANK, Graph
from .models import Edge, Node, Person
from .seed_import import slug

RELATIONS = {"requires": "needs", "produces": "produces"}  # edge type: the card rule that asks about it
VOTED = ("requires", "produces", "gates")
DECLINED = "declined"  # task property: {"<edge type>|<other end>": [ids of people who said no]}
MAX_OPEN_SUGGESTIONS = 2
NAME_MIN, NAME_MAX = 2, 40
_SPLIT = re.compile(r"\b(?:to|with|against|from|for|into|and|on|in)\b", re.IGNORECASE)
_ARTICLE = re.compile(r"^(?:the|a|an)\s+", re.IGNORECASE)


def is_stale(when: datetime | None, a: dict) -> bool:
    """True when a fact was last said or agreed longer ago than the assumed number of days.

    A fact with no time (written before times were kept) is unknown, not stale."""
    if when is None:
        return False
    return datetime.now(timezone.utc) - when > timedelta(days=a["stale_after_days"])


# --- names ------------------------------------------------------------------
def thing_id(name: str) -> str:
    return slug("artifact", name)


def objects_in(task_name: str) -> list[str]:
    """The things a task's name mentions: the words after the verb, split at "to", "with" and the like."""
    words = task_name.split()
    out = []
    for part in _SPLIT.split(" ".join(words[1:])):
        part = _ARTICLE.sub("", part.strip())
        if len(part) >= NAME_MIN and thing_id(part) != "artifact:":
            out.append(part[0].upper() + part[1:])
    return list(dict.fromkeys(out))


def clean_name(raw: str) -> str:
    name = re.sub(r"\s+", " ", raw).strip().rstrip(".").strip()
    if not NAME_MIN <= len(name) <= NAME_MAX:
        raise ValueError(f"Use between {NAME_MIN} and {NAME_MAX} characters.")
    if thing_id(name) == "artifact:":
        raise ValueError("Use letters or numbers in the name.")
    return name[0].upper() + name[1:]


def existing(g: Graph, name: str) -> Node | None:
    """A thing already known under this name, whatever its case or spacing."""
    wanted = thing_id(name)
    return next((n for n in g.nodes.values() if n.type == "artifact" and (n.id == wanted or n.name.lower() == name.lower())), None)


def _initials(name: str) -> str | None:
    words = re.findall(r"[A-Za-z0-9]+", name)
    return "".join(w[0] for w in words).lower() if len(words) >= 2 else None


def look_alike(a: str, b: str) -> bool:
    """Worth asking whether two names are one thing: the words match, or one is the other's initials."""
    return similar.score(a, b) >= similar.ASK_FROM or a.lower() == _initials(b) or b.lower() == _initials(a)


# --- two names for one thing ------------------------------------------------------
def same(g: Graph) -> dict[str, str]:
    """Each thing's id, mapped to the id that stands for it. The fullest name stands for the group.

    Worked out once per Graph, which lives for one request."""
    if "_same_things" not in g.__dict__:
        g.__dict__["_same_things"] = _fold(g)
    return g.__dict__["_same_things"]


def names_of(g: Graph, thing: str) -> set[str]:
    """Every id that is the same thing as this one, itself included."""
    canon = same(g)
    head = canon.get(thing, thing)
    return {tid for tid, c in canon.items() if c == head} | {thing}


def _fold(g: Graph) -> dict[str, str]:
    parent = {n.id: n.id for n in g.nodes.values() if n.type == "artifact"}

    def find(x: str) -> str:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for e in g.edges_of("same_as"):
        if e.status == "confirmed" and e.src in parent and e.dst in parent:
            parent[find(e.src)] = find(e.dst)
    groups: dict[str, list[str]] = {}
    for tid in parent:
        groups.setdefault(find(tid), []).append(tid)
    canon = {}
    for members in groups.values():
        chosen = min(members, key=lambda tid: (-len(g.nodes[tid].name), tid))
        canon.update({tid: chosen for tid in members})
    return canon


def touching(g: Graph, thing_ids: set[str]) -> set[str]:
    """Ids of the people who do a task that needs or produces any of these things."""
    tasks = {g.canon(e.src) for e in g.edges if e.type in RELATIONS and e.dst in thing_ids}
    return {p.id for t in tasks for r in g.roles_of_task(t) for p in g.people_in_role(r.id)}


def same_thing_status(g: Graph, first: str, second: str, votes: dict[str, bool]) -> str:
    """One thing when two of the people who use either say so (or the only one does), and nobody says no."""
    if not all(votes.values()):
        return "disputed"
    return "confirmed" if len(votes) >= min(2, max(1, len(touching(g, {first, second})))) else "one_side"


# --- votes on an edge ---------------------------------------------------------------
def _ends(rel: str, task_id: str, other_id: str) -> tuple[str, str]:
    return (other_id, task_id) if rel == "gates" else (task_id, other_id)


def task_edges(g: Graph, rel: str, task_id: str) -> list[Edge]:
    """Edges of this type on the task, under any of its names."""
    members = set(g.members(task_id))
    return [e for e in g.edges_of(rel) if (e.dst if rel == "gates" else e.src) in members]


def edge_of(g: Graph, rel: str, task_id: str, other_id: str) -> Edge | None:
    """The edge between the task and the other end. For a thing, under whichever of its names the edge was written."""
    if rel == "gates":
        return next((e for e in task_edges(g, rel, task_id) if e.src == other_id), None)
    found = [e for e in task_edges(g, rel, task_id) if e.dst in names_of(g, other_id)]
    return min(found, key=lambda e: (e.dst != other_id, -STATUS_RANK[e.status], e.id or 0)) if found else None


def votes(g: Graph, rel: str, task_id: str, other_id: str) -> dict[str, bool]:
    edge = edge_of(g, rel, task_id, other_id)
    if edge is not None:
        return dict(edge.props.get("answers", {}))
    declined = g.nodes[g.canon(task_id)].props.get(DECLINED, {})
    others = {other_id} if rel == "gates" else names_of(g, other_id)
    return {pid: False for other in sorted(others) for pid in declined.get(f"{rel}|{other}", [])}


def vote_status(g: Graph, task_id: str, votes: dict[str, bool]) -> str | None:
    """Agreed when two people who do the task say yes (or the only one does) and nobody says no.

    None when nobody says yes: then there is nothing to hold, and no edge."""
    yes = sum(1 for v in votes.values() if v)
    if not yes:
        return None
    if yes < len(votes):
        return "disputed"
    doers = {p.id for r in g.roles_of_task(task_id) for p in g.people_in_role(r.id)}
    return "confirmed" if yes >= min(2, max(1, len(doers))) else "one_side"


def _set_declined(task: Node, key: str, people: list[str]) -> None:
    declined = {k: v for k, v in task.props.get(DECLINED, {}).items() if k != key}
    if people:
        declined[key] = sorted(people)
    if declined != task.props.get(DECLINED, {}):
        props = {k: v for k, v in task.props.items() if k != DECLINED}
        task.props = {**props, DECLINED: declined} if declined else props


def cast(session: Session, g: Graph, person: Person, rel: str, task_id: str, other_id: str, value: bool,
         name: str | None = None, origin: str = "suggested") -> Edge | None:
    """Record one person's yes or no. `name`: what to call the thing if this yes is the first anyone gave it."""
    all_votes = {**votes(g, rel, task_id, other_id), person.id: value}
    return _settle(session, g, rel, task_id, other_id, all_votes, person, name, origin)


def _settle(session: Session, g: Graph, rel: str, task_id: str, other_id: str, all_votes: dict[str, bool],
            person: Person | None = None, name: str | None = None, origin: str = "suggested",
            known: Edge | None = None) -> Edge | None:
    """Make the stored edge match the votes: there while somebody says yes, gone otherwise.

    `known`: the stored edge these votes came from. Without it the edge is looked up, which across
    two names for one task can find a different edge than the one whose votes were read."""
    key = f"{rel}|{other_id}"
    edge = known if known is not None else edge_of(g, rel, task_id, other_id)
    status = vote_status(g, task_id, all_votes)
    if status is None:
        if edge is not None:
            session.delete(edge)
            g.edges.remove(edge)
        _set_declined(g.nodes[g.canon(task_id)], key, list(all_votes))
        return None
    if other_id not in g.nodes:
        props = {"origin": origin, "reported_by": person.id} if origin == "reported" and person else {"origin": origin}
        g.nodes[other_id] = Node(id=other_id, type="artifact", name=name or other_id, props=props)
        session.add(g.nodes[other_id])
        session.flush()
    if edge is None:
        src, dst = _ends(rel, g.canon(task_id), other_id)
        edge = Edge(type=rel, src=src, dst=dst, props={}, source="answer", status="one_side",
                    reported_by=person.id if person else None)
        session.add(edge)
        g.edges.append(edge)
    edge.props = {**edge.props, "answers": all_votes}
    edge.status = status
    if status == "confirmed" and person and all_votes.get(person.id):
        edge.confirmed_by = person.id
    _set_declined(g.nodes[g.canon(task_id)], key, [])
    return edge


# --- what to ask about -----------------------------------------------------------------
def suggest(g: Graph, task_id: str, rel: str) -> list[tuple[str, str, str]]:
    """Things worth asking this task's people about: (thing id, name, why it is suggested), likeliest first."""
    canon = same(g)
    out: dict[str, tuple[str, str]] = {}

    def add(tid: str, name: str, why: str) -> None:
        tid = canon.get(tid, tid)
        out.setdefault(tid, (g.nodes[tid].name if tid in g.nodes else name, why))

    for e in task_edges(g, rel, task_id):
        add(e.dst, g.nodes[e.dst].name, "A colleague who does this task said so.")
    if rel == "requires":
        for h in g.handoffs_in(task_id):
            if h.status != "disputed":
                for e in task_edges(g, "produces", h.src):
                    if e.status != "disputed":
                        add(e.dst, g.nodes[e.dst].name,
                            f"People who do “{g.nodes[h.src].name}” say it produces this, and that work comes to you next.")
    else:
        for h in g.handoffs_out(task_id):
            if h.status != "disputed":
                for e in task_edges(g, "requires", h.dst):
                    if e.status != "disputed":
                        add(e.dst, g.nodes[e.dst].name,
                            f"People who do “{g.nodes[h.dst].name}” say they need this, and your work goes to them next.")
    for name in objects_in(g.nodes[g.canon(task_id)].name):
        known = existing(g, name)
        add(known.id if known else thing_id(name), name, "The task's name mentions it.")
    return [(tid, name, why) for tid, (name, why) in out.items()]


def stands(g: Graph, task_id: str, rel: str) -> bool:
    """Whether the task has anything in this direction that somebody says yes to and nobody disputes."""
    return any(e.status in ("one_side", "confirmed") for e in task_edges(g, rel, task_id))


def look_alike_pairs(g: Graph) -> list[tuple[Node, Node]]:
    """Pairs of things that may be one thing, not yet agreed to be the same."""
    canon = same(g)
    known = sorted((n for n in g.nodes.values() if n.type == "artifact"), key=lambda n: n.id)
    return [(a, b) for i, a in enumerate(known) for b in known[i + 1:]
            if canon[a.id] != canon[b.id] and look_alike(a.name, b.name)]


# --- reading ----------------------------------------------------------------------------
def when(edge: Edge) -> datetime | None:
    """When the fact was last agreed, or failing that last said."""
    return (edge.confirmed_at if edge.status == "confirmed" else None) or edge.updated_at or edge.created_at


def fact(edge: Edge, a: dict | None = None) -> dict:
    """An edge as a fact for a result page or an agent: no person's name or id in it."""
    answers = edge.props.get("answers")
    at = when(edge)
    out = {"status": edge.status, "source": edge.source, "at": at.isoformat(timespec="seconds") if at else None}
    if isinstance(answers, dict):
        out["agree"] = sum(1 for v in answers.values() if v)
        out["disagree"] = sum(1 for v in answers.values() if not v)
    if a is not None:
        out["stale"] = is_stale(at, a)
    return out


def of_task(g: Graph, task_id: str, a: dict | None = None) -> dict:
    """What the task needs and produces, one entry per thing, with two names for one thing shown as one."""
    canon = same(g)
    out = {}
    for rel, label in RELATIONS.items():
        best: dict[str, Edge] = {}
        for e in task_edges(g, rel, task_id):
            head = canon.get(e.dst, e.dst)
            if head not in best or STATUS_RANK[e.status] > STATUS_RANK[best[head].status]:
                best[head] = e
        out[label] = sorted((
            {"id": head, "name": g.nodes[head].name,
             "also_called": sorted(g.nodes[t].name for t, c in canon.items() if c == head and t != head),
             **fact(e, a)}
            for head, e in best.items()), key=lambda t: t["name"])
    return out


# --- one person's data --------------------------------------------------------------------
def owns(g: Graph, edge: Edge) -> bool:
    """Edges whose votes this module looks after when a person is forgotten."""
    return edge.type in VOTED or (edge.type == "same_as" and g.nodes[edge.src].type == "artifact")


def forget(session: Session, g: Graph, pid: str) -> int:
    """Take one person's votes out of things and gates, and work out again what is left."""
    touched = 0
    for edge in [e for e in g.edges if owns(g, e)]:
        answers = edge.props.get("answers", {})
        if edge.reported_by == pid:
            edge.reported_by = None
        if edge.confirmed_by == pid:
            edge.confirmed_by = None
        if pid not in answers:
            continue
        touched += 1
        left = {k: v for k, v in answers.items() if k != pid}
        if edge.type == "same_as":
            if left:
                edge.props = {**edge.props, "answers": left}
                if not edge.props.get("separated_by"):  # an administrator's decision stands
                    edge.status = same_thing_status(g, edge.src, edge.dst, left)
            else:
                session.delete(edge)
                g.edges.remove(edge)
        else:
            task_id, other_id = (edge.dst, edge.src) if edge.type == "gates" else (edge.src, edge.dst)
            _settle(session, g, edge.type, task_id, other_id, left, known=edge)
    for node in g.nodes.values():
        if node.type == "task" and any(pid in people for people in node.props.get(DECLINED, {}).values()):
            touched += 1
            for key, people in dict(node.props[DECLINED]).items():
                _set_declined(node, key, [p for p in people if p != pid])
        if node.type == "artifact" and node.props.get("reported_by") == pid:
            node.props = {**node.props, "reported_by": None}
    # A thing nothing points at any more was only ever theirs.
    session.flush()
    used = {end for e in g.edges for end in (e.src, e.dst)}
    for node in [n for n in g.nodes.values() if n.type == "artifact" and n.id not in used]:
        session.delete(node)
        del g.nodes[node.id]
    return touched
