"""An in-memory view of the graph for one request. The pilot graph is small.

When people confirm that two task names are the same piece of work, nothing
is deleted or rewritten. This view folds the two together on read: one of
them stands for both (the "canonical" task), the other's name becomes an
"also called", and handoffs touching either are shown on the canonical one.
Undoing a merge is therefore just a matter of the same-as edge's status.
"""
from collections import deque
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Answer, Edge, Node, Person

ORIGIN_RANK = {"event_log": 0, "sop": 1, "reported": 2}
STATUS_RANK = {"confirmed": 3, "record": 3, "one_side": 2, "disputed": 1}


@dataclass(frozen=True)
class Handoff:
    """A handoff between two canonical tasks. `edge` is the stored edge it stands for."""
    edge: Edge
    src: str
    dst: str

    @property
    def status(self) -> str:
        return self.edge.status


class Graph:
    def __init__(self, session: Session):
        self.nodes: dict[str, Node] = {n.id: n for n in session.scalars(select(Node))}
        self.edges: list[Edge] = list(session.scalars(select(Edge).order_by(Edge.id)))
        self.people: dict[str, Person] = {p.id: p for p in session.scalars(select(Person))}
        self._canon = self._fold_same_tasks()
        self._handoffs = self._fold_handoffs()

    # --- merged tasks ---------------------------------------------------------
    def _fold_same_tasks(self) -> dict[str, str]:
        parent = {n.id: n.id for n in self.nodes.values() if n.type == "task"}

        def find(x: str) -> str:
            while parent[x] != x:
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x

        for e in self.edges:
            if e.type == "same_as" and e.status == "confirmed" and e.src in parent and e.dst in parent:
                parent[find(e.src)] = find(e.dst)

        groups: dict[str, list[str]] = {}
        for task_id in parent:
            groups.setdefault(find(task_id), []).append(task_id)

        def standing(task_id: str):  # which name stands for the group: records beat reports, busier beats quieter
            props = self.nodes[task_id].props
            return (ORIGIN_RANK.get(props.get("origin"), 3), -(props.get("runs_per_month") or 0), task_id)

        canon = {}
        for members in groups.values():
            chosen = min(members, key=standing)
            for task_id in members:
                canon[task_id] = chosen
        return canon

    def canon(self, task_id: str) -> str:
        return self._canon.get(task_id, task_id)

    def members(self, task_id: str) -> list[str]:
        """The canonical task first, then every task folded into it."""
        head = self.canon(task_id)
        return [head] + sorted(t for t, c in self._canon.items() if c == head and t != head)

    def also_called(self, task_id: str) -> list[str]:
        return [self.nodes[t].name for t in self.members(task_id)[1:]]

    def props(self, task_id: str) -> dict:
        """A task's properties, with anything only a folded-in task knows showing through."""
        members = self.members(task_id)
        if len(members) == 1:
            return self.nodes[members[0]].props
        merged: dict = {}
        for member in reversed(members):  # canonical last, so it wins
            merged.update(self.nodes[member].props)
        logged = [self.nodes[m].props["runs_per_month"] for m in members
                  if self.nodes[m].props.get("origin") == "event_log" and self.nodes[m].props.get("runs_per_month") is not None]
        if len(logged) > 1:
            merged["runs_per_month"] = round(sum(logged), 1)  # two logged names for one task: add their volumes
        # Timings belong to the work, whichever name they were recorded under.
        samples: dict[str, list[float]] = {}
        for member in members:
            for person_id, minutes in (self.nodes[member].props.get("timed_samples") or {}).items():
                samples.setdefault(person_id, []).extend(minutes)
        if samples:
            merged["timed_samples"] = samples
        measured = [(self.nodes[m].props["logged_minutes"], self.nodes[m].props.get("logged_minutes_runs", 0))
                    for m in members if self.nodes[m].props.get("logged_minutes") is not None]
        if len(measured) > 1:
            runs = sum(n for _, n in measured)
            merged["logged_minutes"] = round(sum(minutes * n for minutes, n in measured) / runs, 1) if runs else measured[0][0]
            merged["logged_minutes_runs"] = runs
        return merged

    # --- lookups ------------------------------------------------------------
    def tasks(self) -> list[Node]:
        return sorted((n for n in self.nodes.values() if n.type == "task" and self.canon(n.id) == n.id),
                      key=lambda n: n.name)

    def roles(self) -> list[Node]:
        return sorted((n for n in self.nodes.values() if n.type == "role"), key=lambda n: n.name)

    def edges_of(self, kind: str) -> list[Edge]:
        return [e for e in self.edges if e.type == kind]

    def performs_edge(self, role_id: str, task_id: str) -> Edge | None:
        members = self.members(task_id)
        found = [e for e in self.edges_of("performs") if e.src == role_id and e.dst in members]
        return min(found, key=lambda e: members.index(e.dst)) if found else None

    def tasks_of_role(self, role_id: str) -> list[Node]:
        ids = {self.canon(e.dst) for e in self.edges_of("performs") if e.src == role_id}
        return sorted((self.nodes[i] for i in ids), key=lambda n: n.name)

    def roles_of_task(self, task_id: str) -> list[Node]:
        members = self.members(task_id)
        found = sorted((e for e in self.edges_of("performs") if e.dst in members), key=lambda e: (members.index(e.dst), e.id))
        return list(dict.fromkeys(self.nodes[e.src] for e in found))

    def role_of_task(self, task_id: str) -> Node | None:
        roles = self.roles_of_task(task_id)
        return roles[0] if roles else None

    def people_in_role(self, role_id: str) -> list[Person]:
        return [p for p in self.people.values() if p.role_id == role_id]

    # --- handoffs -------------------------------------------------------------
    def _fold_handoffs(self) -> list[Handoff]:
        best: dict[tuple[str, str], Edge] = {}
        for e in self.edges_of("hands_off_to"):
            key = (self.canon(e.src), self.canon(e.dst))
            if key[0] == key[1]:
                continue  # a handoff between two names for the same task
            if key not in best or STATUS_RANK[e.status] > STATUS_RANK[best[key].status]:
                best[key] = e
        return [Handoff(e, src, dst) for (src, dst), e in best.items()]

    def handoffs(self) -> list[Handoff]:
        return self._handoffs

    def handoffs_out(self, task_id: str) -> list[Handoff]:
        return [h for h in self._handoffs if h.src == self.canon(task_id)]

    def handoffs_in(self, task_id: str) -> list[Handoff]:
        return [h for h in self._handoffs if h.dst == self.canon(task_id)]

    # --- traversal ----------------------------------------------------------
    def downstream(self, task_id: str) -> list[Node]:
        """Every task reachable by following handoffs that are not disputed."""
        start = self.canon(task_id)
        seen: set[str] = set()
        queue = deque([start])
        while queue:
            current = queue.popleft()
            for h in self.handoffs_out(current):
                if h.status != "disputed" and h.dst not in seen and h.dst != start:
                    seen.add(h.dst)
                    queue.append(h.dst)
        return sorted((self.nodes[i] for i in seen), key=lambda n: n.name)

    def flow_levels(self) -> dict[str, int]:
        """Position of each task along the flow, for drawing left to right."""
        level = {t.id: 0 for t in self.tasks()}
        for _ in range(len(level)):
            changed = False
            for h in self._handoffs:
                if h.status != "disputed" and level[h.dst] < level[h.src] + 1 <= len(level):
                    level[h.dst] = level[h.src] + 1
                    changed = True
            if not changed:
                break
        return level


def answers_of(session: Session, person_id: str) -> dict[str, dict]:
    rows = session.scalars(select(Answer).where(Answer.person_id == person_id))
    return {a.card_key: a.value for a in rows}
