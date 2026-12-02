"""Seed the graph from records before anyone is asked anything.

Reads four files from a folder:

    org_chart.csv     person_id, name, role, department
    loaded_cost.csv   role, hourly_rate
    event_log.csv     case_id, activity, user, system, timestamp
    sop_tasks.csv     task, role, system, frequency

From the event log it derives tasks, who performs them, which system they
run in, how often they run, how often a case repeats a step (rework), and
which task follows which. Tasks done outside any logged system come from
the SOP list, with no handoffs: the feed has to ask for those.

    python -m app.seed_import            # reset the database, load the sample
"""
import csv
import re
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

from sqlalchemy.orm import Session

from .db import Base, SessionLocal, engine
from .models import Edge, Node, Person

SAMPLE_DIR = Path(__file__).resolve().parent.parent / "seed" / "sample"
FREQUENCY_RUNS = {"daily": 21, "weekly": 4, "monthly": 1}
OUTSIDE_SYSTEMS = {"email", "chat", "phone", "spreadsheet", "paper"}
# A step B counts as following step A when it does so in at least this share of cases.
HANDOFF_MIN_SHARE = 0.2


def slug(kind: str, name: str) -> str:
    return f"{kind}:{re.sub(r'[^a-z0-9]+', '-', name.lower()).strip('-')}"


def _read(folder: Path, name: str) -> list[dict]:
    with (folder / name).open(newline="") as f:
        return list(csv.DictReader(f))


def reset_schema() -> None:
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)


def import_records(session: Session, folder: Path = SAMPLE_DIR) -> dict:
    nodes: dict[str, Node] = {}
    edges: dict[tuple, Edge] = {}

    def node(kind: str, name: str, **props) -> Node:
        nid = slug(kind, name)
        if nid not in nodes:
            nodes[nid] = Node(id=nid, type=kind, name=name, props=props)
        return nodes[nid]

    def edge(kind: str, src: Node, dst: Node, **props) -> None:
        key = (kind, src.id, dst.id)
        if key not in edges:
            edges[key] = Edge(type=kind, src=src.id, dst=dst.id, props=props, source="record", status="record")

    # 1. Org chart: roles and the people who hold them.
    people = []
    person_role: dict[str, Node] = {}
    headcount: Counter = Counter()
    for row in _read(folder, "org_chart.csv"):
        role = node("role", row["role"], department=row["department"])
        people.append(Person(id=row["person_id"], name=row["name"], role_id=role.id))
        person_role[row["person_id"]] = role
        headcount[role.id] += 1
    for rid, count in headcount.items():
        nodes[rid].props = {**nodes[rid].props, "people": count}

    # 2. Loaded cost per role.
    for row in _read(folder, "loaded_cost.csv"):
        rid = slug("role", row["role"])
        if rid in nodes:
            nodes[rid].props = {**nodes[rid].props, "hourly_rate": float(row["hourly_rate"])}

    # 3. Event log: tasks, performers, systems, volume, rework, order.
    events = _read(folder, "event_log.csv")
    by_case: dict[str, list[tuple[datetime, str]]] = defaultdict(list)
    count: Counter = Counter()
    roles_seen: dict[str, Counter] = defaultdict(Counter)
    systems_seen: dict[str, Counter] = defaultdict(Counter)
    stamps = []
    for row in events:
        ts = datetime.fromisoformat(row["timestamp"])
        stamps.append(ts)
        activity = row["activity"]
        by_case[row["case_id"]].append((ts, activity))
        count[activity] += 1
        systems_seen[activity][row["system"]] += 1
        if row["user"] in person_role:
            roles_seen[activity][person_role[row["user"]].id] += 1

    months = max(1, round((max(stamps) - min(stamps)).days / 30.4)) if stamps else 1
    cases_with: Counter = Counter()
    cases_repeating: Counter = Counter()
    follows: Counter = Counter()
    for steps in by_case.values():
        steps.sort()
        names = [name for _, name in steps]
        for name, n in Counter(names).items():
            cases_with[name] += 1
            if n > 1:
                cases_repeating[name] += 1
        for a, b in zip(names, names[1:]):
            if a != b:
                follows[(a, b)] += 1

    for activity, n in count.items():
        role = nodes[roles_seen[activity].most_common(1)[0][0]]
        system = node("system", systems_seen[activity].most_common(1)[0][0])
        task = node(
            "task",
            activity,
            department=role.props["department"],
            system=system.name,
            origin="event_log",
            runs_per_month=round(n / months, 1),
            rework_rate_record=round(cases_repeating[activity] / cases_with[activity], 3),
        )
        edge("performs", role, task)
        edge("uses", task, system)

    for (a, b), n in follows.items():
        if n >= HANDOFF_MIN_SHARE * len(by_case):
            edge("hands_off_to", nodes[slug("task", a)], nodes[slug("task", b)], cases=n)

    # 4. Tasks from written procedures that no system logs.
    for row in _read(folder, "sop_tasks.csv"):
        role = nodes[slug("role", row["role"])]
        system = node("system", row["system"])
        props = {
            "department": role.props["department"],
            "system": system.name,
            "origin": "sop",
            "outside_system": system.name.lower() in OUTSIDE_SYSTEMS,
        }
        if row["frequency"]:
            props["runs_per_month"] = FREQUENCY_RUNS[row["frequency"]]
        task = node("task", row["task"], **props)
        edge("performs", role, task)
        edge("uses", task, system)

    session.add_all(nodes.values())
    session.flush()
    session.add_all(people)
    session.add_all(edges.values())
    session.commit()
    return {
        "roles": sum(1 for n in nodes.values() if n.type == "role"),
        "tasks": sum(1 for n in nodes.values() if n.type == "task"),
        "systems": sum(1 for n in nodes.values() if n.type == "system"),
        "people": len(people),
        "handoffs_from_records": sum(1 for e in edges.values() if e.type == "hands_off_to"),
    }


def main() -> None:
    reset_schema()
    with SessionLocal() as session:
        print(import_records(session))


if __name__ == "__main__":
    main()
