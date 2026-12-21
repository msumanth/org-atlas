"""Seed the graph from records before anyone is asked anything.

Four kinds of record, each a list of rows with these fields:

    org_chart     person_id, name, role, department
    loaded_cost   role, hourly_rate
    event_log     case_id, activity, user, system, timestamp, started_at (optional)
    sop_tasks     task, role, system, frequency

From the event log it derives tasks, who performs them, which system they
run in, how often they run, how often a case repeats a step (rework), and
which task follows which. Where the log also says when a step was started,
it derives how long the step takes. Tasks done outside any logged system come from
the procedures list, with no handoffs: the feed has to ask for those.

Loading replaces the whole graph and every answer. Nothing is deleted until
the new graph has been built in memory, and it all happens in one
transaction, so a bad file leaves the existing data alone.

    python -m app.seed_import            # reset the database, load the sample
"""
import csv
import hashlib
import re
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from statistics import median

from sqlalchemy import delete
from sqlalchemy.orm import Session

from .db import Base, SessionLocal, engine
from .models import Acknowledgement, Answer, Edge, Invite, Node, Person, SessionToken
from .settings import get_setting, set_setting

SAMPLE_DIR = Path(__file__).resolve().parent.parent / "seed" / "sample"
SAMPLE_PROCESS = "Procure to pay"
SAMPLE_NOTICE = (
    "This is a demonstration with invented data. In a real pilot, this screen tells people what the tool "
    "is for and how their answers will be used."
)
FREQUENCY_RUNS = {"daily": 21, "weekly": 4, "monthly": 1}
OUTSIDE_SYSTEMS = {"email", "chat", "phone", "spreadsheet", "paper", ""}
NO_SYSTEM = "No system recorded"
UNASSIGNED = "Unassigned"
# A step B counts as following step A when it does so in at least this share of cases.
HANDOFF_MIN_SHARE = 0.2
# Start to finish longer than this is not one sitting (left open overnight, say), so it says
# nothing about how long the work takes and is left out.
MAX_SITTING_MINUTES = 12 * 60


class ImportProblem(Exception):
    """The records cannot be loaded as they are. Carries a list of plain-language errors."""

    def __init__(self, errors: list[str]):
        super().__init__("; ".join(errors))
        self.errors = errors


def slug(kind: str, name: str) -> str:
    return f"{kind}:{re.sub(r'[^a-z0-9]+', '-', name.lower()).strip('-')}"


def reset_schema() -> None:
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)


def clear_graph(session: Session) -> None:
    """Remove the graph, the people and everything that hangs off them. Settings and admin sessions stay."""
    session.execute(delete(Answer))
    session.execute(delete(Acknowledgement))
    session.execute(delete(Invite))
    session.execute(delete(SessionToken).where(SessionToken.person_id.is_not(None)))
    session.execute(delete(Edge))
    session.execute(delete(Person))
    session.execute(delete(Node))


def build_graph(session: Session, rows: dict[str, list[dict]], process_name: str, sample: bool = False,
                mode: str = "replace") -> tuple[dict, list[str]]:
    """mode "replace": start again. mode "update": lay these records over what is there, keeping
    every answer, link and anything people added."""
    if mode not in ("replace", "update"):
        raise ImportProblem(["The import must either replace or update."])
    org_chart = rows.get("org_chart") or []
    events = rows.get("event_log") or []
    sop = rows.get("sop_tasks") or []
    errors: list[str] = []
    warnings: list[str] = []
    if not org_chart:
        errors.append("The org chart is empty. It is needed to know who holds which role.")
    if not events and not sop:
        errors.append("There are no tasks: give an event log, a procedures list, or both.")
    if errors:
        raise ImportProblem(errors)

    nodes: dict[str, Node] = {}
    by_name: dict[tuple[str, str], Node] = {}
    edges: dict[tuple, Edge] = {}

    def node(kind: str, name: str, **props) -> Node:
        if (kind, name) not in by_name:
            nid = slug(kind, name)
            if nid in nodes or nid.endswith(":"):  # two names that reduce to the same id, or to nothing
                nid = f"{nid}-{hashlib.sha1(name.encode()).hexdigest()[:6]}"
            nodes[nid] = by_name[(kind, name)] = Node(id=nid, type=kind, name=name, props=props)
        return by_name[(kind, name)]

    def edge(kind: str, src: Node, dst: Node, **props) -> None:
        key = (kind, src.id, dst.id)
        if key not in edges:
            edges[key] = Edge(type=kind, src=src.id, dst=dst.id, props=props, source="record", status="record")

    # 1. Org chart: roles and the people who hold them.
    people = []
    person_role: dict[str, Node] = {}
    headcount: Counter = Counter()
    for row in org_chart:
        role = node("role", row["role"], department=row["department"])
        # The department is also a node of its own, so it can be exported and, later, nested.
        # The text on the role stays: everything that reads it goes on working.
        edge("part_of", role, node("unit", row["department"]))
        people.append(Person(id=row["person_id"], name=row["name"], role_id=role.id))
        person_role[row["person_id"]] = role
        headcount[role.id] += 1
    for rid, count in headcount.items():
        nodes[rid].props = {**nodes[rid].props, "people": count}

    # 2. Loaded cost per role.
    unknown_cost_roles = []
    for row in rows.get("loaded_cost") or []:
        role = by_name.get(("role", row["role"]))
        if role is None:
            unknown_cost_roles.append(row["role"])
        else:
            role.props = {**role.props, "hourly_rate": row["hourly_rate"]}
    if unknown_cost_roles:
        warnings.append("Cost given for roles not in the org chart, ignored: " + ", ".join(sorted(set(unknown_cost_roles))) + ".")
    no_rate = sorted(n.name for n in nodes.values() if n.type == "role" and "hourly_rate" not in n.props)
    if no_rate:
        warnings.append("No loaded cost for: " + ", ".join(no_rate) + ". Their tasks get no payback figure until a rate is set.")

    # 3. Event log: tasks, performers, systems, volume, rework, order.
    by_case: dict[str, list[tuple[datetime, str]]] = defaultdict(list)
    count: Counter = Counter()
    roles_seen: dict[str, Counter] = defaultdict(Counter)
    systems_seen: dict[str, Counter] = defaultdict(Counter)
    stamps = []
    by_person: dict[str, Counter] = defaultdict(Counter)
    unknown_users: Counter = Counter()
    took: dict[str, list[float]] = defaultdict(list)  # minutes from start to finish, per activity
    backwards = too_long = 0
    for row in events:
        ts = row["timestamp"]
        stamps.append(ts)
        activity = row["activity"]
        if row.get("started_at"):
            minutes = (ts - row["started_at"]).total_seconds() / 60
            if minutes < 0:
                backwards += 1
            elif minutes > MAX_SITTING_MINUTES:
                too_long += 1
            elif minutes > 0:  # the same stamp twice means the system did not really record a start
                took[activity].append(minutes)
        by_case[row["case_id"]].append((ts, activity))
        count[activity] += 1
        systems_seen[activity][row["system"]] += 1
        if row["user"] in person_role:
            roles_seen[activity][person_role[row["user"]].id] += 1
            by_person[activity][row["user"]] += 1
        else:
            unknown_users[row["user"]] += 1
    if unknown_users:
        sample_users = ", ".join(sorted(unknown_users)[:5])
        warnings.append(f"Log events by people not in the org chart: {sum(unknown_users.values())} events, "
                        f"{len(unknown_users)} user ids (for example {sample_users}).")

    if backwards:
        warnings.append(f"Event log: {backwards} rows start after they finish. Their times were left out.")
    if too_long:
        warnings.append(f"Event log: {too_long} rows took over {MAX_SITTING_MINUTES // 60} hours from start to finish, "
                        "which is not one sitting. Their times were left out.")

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

    orphans = []
    for activity, n in count.items():
        role = nodes[roles_seen[activity].most_common(1)[0][0]] if roles_seen[activity] else None
        system = node("system", systems_seen[activity].most_common(1)[0][0])
        task = node(
            "task",
            activity,
            department=role.props["department"] if role else UNASSIGNED,
            system=system.name,
            origin="event_log",
            runs_per_month=round(n / months, 1),
            rework_rate_record=round(cases_repeating[activity] / cases_with[activity], 3),
            # Each person's own logged volume, to check their stated volume against (validation.py).
            runs_by_person={pid: round(c / months, 1) for pid, c in by_person[activity].items()},
        )
        if took[activity]:
            # The middle value, so a few runs left open over lunch do not drag it up.
            task.props = {**task.props, "logged_minutes": round(median(took[activity]), 1),
                          "logged_minutes_runs": len(took[activity])}
        if role:
            edge("performs", role, task)
        else:
            orphans.append(activity)
        edge("uses", task, system)
    if orphans:
        warnings.append("No one in the org chart performs these logged tasks, so nobody will be asked about them: "
                        + ", ".join(sorted(orphans)) + ".")

    for (a, b), n in follows.items():
        if n >= HANDOFF_MIN_SHARE * len(by_case):
            edge("hands_off_to", by_name[("task", a)], by_name[("task", b)], cases=n)

    # 4. Tasks from written procedures that no system logs.
    bad_roles = sorted({row["role"] for row in sop if ("role", row["role"]) not in by_name})
    if bad_roles:
        raise ImportProblem(["The procedures list names roles that are not in the org chart: " + ", ".join(bad_roles) + "."])
    for row in sop:
        role = by_name[("role", row["role"])]
        system = node("system", row["system"] or NO_SYSTEM)
        props = {
            "department": role.props["department"],
            "system": system.name,
            "origin": "sop",
            "outside_system": row["system"].lower() in OUTSIDE_SYSTEMS,
        }
        if row["frequency"]:
            props["runs_per_month"] = FREQUENCY_RUNS[row["frequency"]]
        if ("task", row["task"]) in by_name:
            warnings.append(f"“{row['task']}” is in both the log and the procedures list; the log's version is kept.")
            continue
        task = node("task", row["task"], **props)
        edge("performs", role, task)
        edge("uses", task, system)

    # Everything checked and built: only now change what is there.
    kept: dict = {}
    if mode == "update":
        kept = _lay_over(session, nodes, people, edges, warnings)
    else:
        clear_graph(session)
        session.add_all(nodes.values())
        session.flush()
        session.add_all(people)
        session.add_all(edges.values())
        # Things recorded about tasks that no longer exist: language-model output, walkthroughs, shadow runs.
        for stale in ("wording", "ai_pairs", "specs", "walkthroughs", "shadow_runs"):
            set_setting(session, stale, None)
    set_setting(session, "process", {"name": process_name, "sample": sample})
    # When the records were loaded and the period the log covers: the time on every fact that came from records.
    set_setting(session, "records", {
        "imported_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "log_from": min(stamps).date().isoformat() if stamps else None,
        "log_to": max(stamps).date().isoformat() if stamps else None,
    })
    session.commit()
    summary = {
        **kept,
        "roles": sum(1 for n in nodes.values() if n.type == "role"),
        "tasks": sum(1 for n in nodes.values() if n.type == "task"),
        "systems": sum(1 for n in nodes.values() if n.type == "system"),
        "people": len(people),
        "handoffs_from_records": sum(1 for e in edges.values() if e.type == "hands_off_to"),
        "tasks_with_logged_time": sum(1 for n in nodes.values() if n.props.get("logged_minutes") is not None),
    }
    return summary, warnings


def _lay_over(session: Session, nodes: dict[str, Node], people: list[Person], edges: dict[tuple, Edge],
              warnings: list[str]) -> dict:
    """Update in place. Record facts are refreshed; anything people said or added is left alone."""
    from sqlalchemy import func, select

    existing_nodes = {n.id: n for n in session.scalars(select(Node))}
    existing_people = {p.id: p for p in session.scalars(select(Person))}
    existing_edges = {(e.type, e.src, e.dst): e for e in session.scalars(select(Edge))}

    new_tasks = 0
    for nid, node in nodes.items():
        current = existing_nodes.get(nid)
        if current is None:
            session.add(node)
            new_tasks += node.type == "task"
        else:
            current.name = node.name
            current.props = {**current.props, **node.props}  # record facts win; answers are other keys
    session.flush()

    new_people = 0
    for person in people:
        current = existing_people.get(person.id)
        if current is None:
            session.add(person)
            new_people += 1
        else:
            current.name, current.role_id = person.name, person.role_id

    for key, edge in edges.items():
        current = existing_edges.get(key)
        if current is None:
            session.add(edge)
        else:
            current.props = {**current.props, **edge.props}  # status and votes stay as people left them

    gone_tasks = sorted(n.name for nid, n in existing_nodes.items()
                        if n.type == "task" and nid not in nodes and n.props.get("origin") in ("event_log", "sop"))
    if gone_tasks:
        warnings.append("No longer in the records, but kept with their answers: " + ", ".join(gone_tasks) + ".")
    gone_people = sorted(p.name for pid, p in existing_people.items() if pid not in {x.id for x in people})
    if gone_people:
        warnings.append("No longer in the org chart, but kept with their answers and links: " + ", ".join(gone_people) + ".")
    return {"new_tasks": new_tasks, "new_people": new_people,
            "answers_kept": session.scalar(select(func.count()).select_from(Answer))}


def import_records(session: Session, folder: Path = SAMPLE_DIR) -> dict:
    """Load the sample that ships with the code."""
    from .importer import read_csv

    rows = {kind: read_csv((folder / f"{kind}.csv").read_bytes(), kind)[0]
            for kind in ("org_chart", "loaded_cost", "event_log", "sop_tasks")}
    summary, _ = build_graph(session, rows, SAMPLE_PROCESS, sample=True)
    if not get_setting(session, "notice"):
        set_setting(session, "notice", SAMPLE_NOTICE)
        session.commit()
    return summary


def main() -> None:
    reset_schema()
    with SessionLocal() as session:
        print(import_records(session))


if __name__ == "__main__":
    main()
