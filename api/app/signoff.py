"""Sign-offs: who may say yes to a task, up to what amount, what waits for that yes, and who answers for a task.

Four rules this module keeps:

1. A Decision stands beside every task whose "sign-off required" answer is
   settled as yes. The system makes it, with a `gates` edge to its own task.
   When that answer stops being yes the Decision is switched off, not deleted:
   it leaves every reading and no card asks about it, and it comes back with
   everything people said if the answer turns to yes again.
2. A role is named by someone who does the task and confirmed by someone who
   holds the role (`approves` Role -> Decision, `accountable_for` Role -> Task).
   Naming your own role is that confirmation. A no from the role disputes it.
3. A limit is a yes, then an exact amount. Two different amounts leave the
   limit disputed, and then no amount is given out.
4. Which other tasks wait for a sign-off is voted on by the people who do the
   waiting task, with the vote mechanics of things.py.
"""
from sqlalchemy.orm import Session

from . import things
from .graph import STATUS_RANK, Graph
from .models import Edge, Node, Person

ROLE_EDGES = ("approves", "accountable_for")
ROLE_OPTION_LIMIT = 8
AMOUNT_MAX = 1_000_000_000_000


# --- decisions ----------------------------------------------------------------------------
def decision_id(task_id: str) -> str:
    return "decision:" + task_id.split(":", 1)[1]


def decisions_of(g: Graph, task_id: str) -> list[Node]:
    """Every Decision beside this task under any of its names, the standing name's first.

    Two names for one task can each have brought a Decision. They are one sign-off: the first
    stands for all of them, and what people said on the others is read through it."""
    members = g.members(task_id)
    return sorted((n for n in g.nodes.values() if n.type == "decision" and n.props.get("task") in members),
                  key=lambda n: (members.index(n.props["task"]), n.id))


def decision_of(g: Graph, task_id: str, active_only: bool = True) -> Node | None:
    """The Decision that stands for this task's sign-off."""
    found = decisions_of(g, task_id)
    if not found or (active_only and not found[0].props.get("active")):
        return None
    return found[0]


def decisions(g: Graph) -> list[Node]:
    """Every Decision that is switched on."""
    return sorted((n for n in g.nodes.values() if n.type == "decision" and n.props.get("active")), key=lambda n: n.id)


def task_of(g: Graph, decision: Node) -> Node:
    return g.nodes[g.canon(decision.props["task"])]


def sync(session: Session, g: Graph) -> None:
    """Make the Decisions match the tasks' sign-off answers. Safe to call at any time."""
    for task in g.tasks():
        wanted = g.props(task.id).get("sign_off_required") is True
        found = decisions_of(g, task.id)
        if not found and wanted:
            decision = Node(id=decision_id(task.id), type="decision", name=f"Sign-off on {task.name}",
                            props={"task": task.id, "active": True})
            session.add(decision)
            g.nodes[decision.id] = decision
            session.flush()
            gate = Edge(type="gates", src=decision.id, dst=task.id, props={"own": True}, source="answer", status="confirmed")
            session.add(gate)
            g.edges.append(gate)
        for place, decision in enumerate(found):
            active = wanted and place == 0  # one sign-off per task, however many names the task has
            if bool(decision.props.get("active")) != active:
                decision.props = {**decision.props, "active": active}


# --- a role named for something, and confirmed by the role ------------------------------------
def _same_target(g: Graph, kind: str, target_id: str) -> list[str]:
    """The target under every name it has: a task's names, or the Decisions of a task's names."""
    if kind == "approves":
        target = g.nodes.get(target_id)
        return [d.id for d in decisions_of(g, target.props["task"])] if target is not None else [target_id]
    return g.members(target_id)


def _preferred(edge: Edge, target_id: str) -> tuple:
    return (edge.dst == target_id, STATUS_RANK[edge.status], -(edge.id or 0))


def role_edge(g: Graph, kind: str, role_id: str, target_id: str) -> Edge | None:
    """This role's edge to the target, under whichever of the target's names it was said."""
    targets = _same_target(g, kind, target_id)
    found = [e for e in g.edges_of(kind) if e.src == role_id and e.dst in targets]
    return max(found, key=lambda e: _preferred(e, target_id)) if found else None


def role_edges(g: Graph, kind: str, target_id: str) -> list[Edge]:
    """One edge per role named for the target, counting every name the target has."""
    targets = _same_target(g, kind, target_id)
    best: dict[str, Edge] = {}
    for e in g.edges_of(kind):
        if e.dst in targets and (e.src not in best or _preferred(e, target_id) > _preferred(best[e.src], target_id)):
            best[e.src] = e
    return sorted(best.values(), key=lambda e: (e.props.get("above") is not None, e.id or 0))


def _role_status(edge: Edge) -> str | None:
    """Agreed when someone in the role says yes and nobody in it says no.

    None when nobody names the role any more and nobody in it says yes: then nothing holds the edge up."""
    answers = edge.props.get("answers", {})
    if any(answers.values()):
        return "confirmed" if all(answers.values()) else "disputed"
    if not edge.props.get("named_by"):
        return None
    return "disputed" if answers else "one_side"


def name_role(session: Session, g: Graph, person: Person, kind: str, role_id: str, target_id: str,
              above: str | None = None) -> Edge:
    """Someone names the role. If they hold it themselves, that is also the role's yes."""
    edge = role_edge(g, kind, role_id, target_id)
    if edge is None:
        edge = Edge(type=kind, src=role_id, dst=target_id, props={}, source="answer", status="one_side",
                    reported_by=person.id)
        session.add(edge)
        g.edges.append(edge)
    props = {**edge.props, "named_by": sorted({*edge.props.get("named_by", []), person.id})}
    if above and "above" not in props:
        props["above"] = above
    if person.role_id == role_id:
        props["answers"] = {**props.get("answers", {}), person.id: True}
    edge.props = props
    edge.status = _role_status(edge)
    if edge.status == "confirmed" and person.role_id == role_id:
        edge.confirmed_by = person.id
    return edge


def answer_role(session: Session, g: Graph, person: Person, kind: str, role_id: str, target_id: str, value: bool) -> Edge:
    """Someone who holds the role says yes or no to it."""
    edge = role_edge(g, kind, role_id, target_id)
    edge.props = {**edge.props, "answers": {**edge.props.get("answers", {}), person.id: value}}
    edge.status = _role_status(edge)
    if edge.status == "confirmed" and value:
        edge.confirmed_by = person.id
    return edge


def role_options(g: Graph, own: Node, task_id: str, leave_out: set[str] = frozenset()) -> list[dict]:
    """Roles to pick from, the likeliest first: your own, your department, the teams next to the task, then the rest."""
    near = {r.id for h in g.handoffs_in(task_id) + g.handoffs_out(task_id) for t in (h.src, h.dst) for r in g.roles_of_task(t)}
    roles = sorted((r for r in g.roles() if r.id not in leave_out), key=lambda r: (
        r.id != own.id, r.props.get("department") != own.props.get("department"), r.id not in near, r.name))
    return [{"value": r.id, "label": f"My own role ({r.name})" if r.id == own.id else r.name}
            for r in roles[:ROLE_OPTION_LIMIT]]


# --- limits -----------------------------------------------------------------------------------
def _limit(g: Graph, edge: Edge) -> dict:
    """What the role's people say about a limit, worked out from their answers."""
    said = edge.props.get("limit_answers", {})
    amounts = {pid: n for pid, n in edge.props.get("amounts", {}).items() if said.get(pid)}
    if not said:
        return {"has_limit": None, "up_to": None, "limit_status": None}
    holders = max(1, len(g.people_in_role(edge.src)))
    if len(set(said.values())) > 1 or len(set(amounts.values())) > 1:
        has = None if len(set(said.values())) > 1 else True
        return {"has_limit": has, "up_to": None, "limit_status": "disputed"}
    has = next(iter(said.values()))
    count = len(amounts) if has else len(said)
    status = "confirmed" if count >= min(2, holders) else "one_side"
    return {"has_limit": has, "up_to": next(iter(amounts.values())) if amounts else None, "limit_status": status}


def _store_limit(g: Graph, edge: Edge, props: dict) -> None:
    edge.props = props
    worked = _limit(g, edge)
    kept = {k: v for k, v in props.items() if k not in worked}
    edge.props = {**kept, **worked} if worked["limit_status"] else kept


def say_limit(g: Graph, person: Person, role_id: str, decision_id_: str, value: bool) -> Edge:
    edge = role_edge(g, "approves", role_id, decision_id_)
    _store_limit(g, edge, {**edge.props, "limit_answers": {**edge.props.get("limit_answers", {}), person.id: value}})
    return edge


def say_amount(g: Graph, person: Person, role_id: str, decision_id_: str, amount: float) -> Edge:
    edge = role_edge(g, "approves", role_id, decision_id_)
    _store_limit(g, edge, {**edge.props, "amounts": {**edge.props.get("amounts", {}), person.id: amount}})
    return edge


def clean_amount(value) -> float | int:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value != value:
        raise ValueError("this card needs a number")
    if not 0 < value <= AMOUNT_MAX:
        raise ValueError("The amount has to be more than zero.")
    value = round(float(value), 2)
    return int(value) if value == int(value) else value


# --- reading -------------------------------------------------------------------------------------
def _role_fact(g: Graph, edge: Edge, a: dict | None) -> dict:
    return {"role": g.nodes[edge.src].name, "role_id": edge.src, **things.fact(edge, a)}


def of_task(g: Graph, task_id: str, a: dict | None = None) -> dict:
    """The task's own sign-off (None when it has none) and the other tasks' sign-offs it waits for."""
    decision = decision_of(g, task_id)
    sign_off = None
    if decision is not None:
        sign_off = {"decision": decision.id, "approvers": [{
            **_role_fact(g, e, a),
            "has_limit": e.props.get("has_limit"),
            "up_to": e.props.get("up_to"),
            "limit_status": e.props.get("limit_status"),
            "above": g.nodes[e.props["above"]].name if e.props.get("above") in g.nodes else None,
        } for e in role_edges(g, "approves", decision.id)]}
    waits: dict[str, Edge] = {}
    for e in things.task_edges(g, "gates", task_id):
        if e.props.get("own"):
            continue
        standing = decisions_of(g, g.nodes[e.src].props["task"])[0]
        if standing.props.get("active") and (standing.id not in waits or STATUS_RANK[e.status] > STATUS_RANK[waits[standing.id].status]):
            waits[standing.id] = e
    waits_for = [{"decision": d, "task": task_of(g, g.nodes[d]).name, **things.fact(e, a)} for d, e in waits.items()]
    return {"sign_off": sign_off, "waits_for": sorted(waits_for, key=lambda w: w["task"])}


def approver_for(g: Graph, task_id: str, amount: float | None = None) -> dict:
    """Which roles may sign the task off, for this amount if one is given.

    `roles`: agreed, and the amount is within what they may sign. `unconfirmed`: named, not yet
    confirmed by the role. `disputed`: the role or its limit is disputed. `unknown`: the role is
    agreed but nobody has said whether it has a limit."""
    out: dict[str, list[str]] = {"roles": [], "unconfirmed": [], "disputed": [], "unknown": []}
    decision = decision_of(g, task_id)
    for e in role_edges(g, "approves", decision.id) if decision else []:
        name = g.nodes[e.src].name
        if e.status == "one_side":
            out["unconfirmed"].append(name)
        elif e.status == "disputed" or e.props.get("limit_status") == "disputed":
            out["disputed"].append(name)
        elif amount is None or e.props.get("has_limit") is False:
            out["roles"].append(name)
        elif e.props.get("up_to") is None:
            out["unknown"].append(name)
        elif amount <= e.props["up_to"]:
            out["roles"].append(name)
    return {"sign_off_needed": decision is not None, **{k: sorted(v) for k, v in out.items()}}


def accountable(g: Graph, task_id: str, a: dict | None = None) -> dict | None:
    """The role that answers for the task: the agreed one if there is one, else the best of what was said."""
    members = set(g.members(task_id))
    found = [e for e in g.edges_of("accountable_for") if e.dst in members]
    if not found:
        return None
    best = max(found, key=lambda e: (STATUS_RANK[e.status], -(e.id or 0)))
    return _role_fact(g, best, a)


def facts(g: Graph, task_id: str, a: dict | None = None) -> dict:
    """Everything phase 8 knows about one task, for the task page: no person's name or id in it."""
    return {**things.of_task(g, task_id, a), **of_task(g, task_id, a), "answers_for": accountable(g, task_id, a),
            "currency": (a or {}).get("currency", "")}


def for_outline(g: Graph, task_id: str) -> dict:
    """The same facts, cut down to what a drafted automation outline should be told."""
    told = facts(g, task_id)
    approvers = []
    for item in (told["sign_off"] or {}).get("approvers", []):
        entry = {"role": item["role"], "status": item["status"]}
        if item["limit_status"] == "disputed":
            entry["limit"] = "people in the role disagree about it"
        elif item["up_to"] is not None:
            entry["up_to"] = item["up_to"]
        if item["above"]:
            entry["above_the_limit_of"] = item["above"]
        approvers.append(entry)
    who = told["answers_for"]
    return {
        "needs_before_it_can_start": [{"thing": t["name"], "status": t["status"]} for t in told["needs"]],
        "produces": [{"thing": t["name"], "status": t["status"]} for t in told["produces"]],
        "signed_off_by": approvers,
        "waits_for_sign_off_on": [{"task": w["task"], "status": w["status"]} for w in told["waits_for"]],
        "role_that_answers_for_it": {"role": who["role"], "status": who["status"]} if who else None,
    }


def named_by(g: Graph, pid: str) -> list[str]:
    """For a person's export: the roles they named, in words."""
    out = []
    for e in g.edges:
        if e.type in ROLE_EDGES and pid in e.props.get("named_by", []):
            role, target = g.nodes[e.src], g.nodes[e.dst]
            out.append(f"{role.name} signs off {task_of(g, target).name}" if e.type == "approves"
                       else f"{role.name} answers for {target.name}")
    return sorted(out)


# --- one person's data --------------------------------------------------------------------------
def owns(edge: Edge) -> bool:
    return edge.type in ROLE_EDGES


def forget(session: Session, g: Graph, pid: str) -> int:
    """Take one person out of every named role and limit, and work out again what is left."""
    touched = 0
    for edge in [e for e in g.edges if owns(e)]:
        props = edge.props
        mine = (pid in props.get("named_by", []) or any(pid in props.get(k, {}) for k in ("answers", "limit_answers", "amounts"))
                or pid in (edge.reported_by, edge.confirmed_by))
        if not mine:
            continue
        touched += 1
        left = {**props, "named_by": [p for p in props.get("named_by", []) if p != pid]}
        for key in ("answers", "limit_answers", "amounts"):
            if key in props:
                left[key] = {k: v for k, v in props[key].items() if k != pid}
        left = {k: v for k, v in left.items() if v or k in ("above", "has_limit")}
        if edge.reported_by == pid:
            edge.reported_by = None
        if edge.confirmed_by == pid:
            edge.confirmed_by = None
        edge.props = left
        status = _role_status(edge)
        if status is None:
            session.delete(edge)
            g.edges.remove(edge)
            continue
        edge.status = status
        if edge.type == "approves":
            _store_limit(g, edge, {k: v for k, v in left.items() if k not in ("has_limit", "up_to", "limit_status")})
    sync(session, g)
    return touched
