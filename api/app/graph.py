"""An in-memory view of the graph for one request. The pilot graph is small."""
from collections import deque

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Answer, Edge, Node, Person


class Graph:
    def __init__(self, session: Session):
        self.nodes: dict[str, Node] = {n.id: n for n in session.scalars(select(Node))}
        self.edges: list[Edge] = list(session.scalars(select(Edge).order_by(Edge.id)))
        self.people: dict[str, Person] = {p.id: p for p in session.scalars(select(Person))}

    # --- lookups ------------------------------------------------------------
    def tasks(self) -> list[Node]:
        return sorted((n for n in self.nodes.values() if n.type == "task"), key=lambda n: n.name)

    def roles(self) -> list[Node]:
        return sorted((n for n in self.nodes.values() if n.type == "role"), key=lambda n: n.name)

    def edges_of(self, kind: str) -> list[Edge]:
        return [e for e in self.edges if e.type == kind]

    def performs_edge(self, role_id: str, task_id: str) -> Edge | None:
        return next((e for e in self.edges_of("performs") if e.src == role_id and e.dst == task_id), None)

    def tasks_of_role(self, role_id: str) -> list[Node]:
        ids = {e.dst for e in self.edges_of("performs") if e.src == role_id}
        return sorted((self.nodes[i] for i in ids), key=lambda n: n.name)

    def role_of_task(self, task_id: str) -> Node | None:
        edge = next((e for e in self.edges_of("performs") if e.dst == task_id), None)
        return self.nodes[edge.src] if edge else None

    def handoffs_out(self, task_id: str) -> list[Edge]:
        return [e for e in self.edges_of("hands_off_to") if e.src == task_id]

    def handoffs_in(self, task_id: str) -> list[Edge]:
        return [e for e in self.edges_of("hands_off_to") if e.dst == task_id]

    def people_in_role(self, role_id: str) -> list[Person]:
        return [p for p in self.people.values() if p.role_id == role_id]

    # --- traversal ----------------------------------------------------------
    def downstream(self, task_id: str) -> list[Node]:
        """Every task reachable by following handoffs that are not disputed."""
        seen: set[str] = set()
        queue = deque([task_id])
        while queue:
            current = queue.popleft()
            for e in self.handoffs_out(current):
                if e.status != "disputed" and e.dst not in seen and e.dst != task_id:
                    seen.add(e.dst)
                    queue.append(e.dst)
        return sorted((self.nodes[i] for i in seen), key=lambda n: n.name)

    def flow_levels(self) -> dict[str, int]:
        """Position of each task along the flow, for drawing left to right."""
        level = {t.id: 0 for t in self.tasks()}
        for _ in range(len(level)):
            changed = False
            for e in self.edges_of("hands_off_to"):
                if e.status != "disputed" and level[e.dst] < level[e.src] + 1 <= len(level):
                    level[e.dst] = level[e.src] + 1
                    changed = True
            if not changed:
                break
        return level


def answers_of(session: Session, person_id: str) -> dict[str, dict]:
    rows = session.scalars(select(Answer).where(Answer.person_id == person_id))
    return {a.card_key: a.value for a in rows}
