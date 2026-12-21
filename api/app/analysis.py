"""Automation score, cost, risk and the 1-3-1 recommendation, per task.

Everything is computed from the graph on request. The constants live in
assumptions.py and are placeholders, not agreed figures.
"""
import math
from statistics import median

from . import assumptions as A
from .graph import Graph
from .models import Node


def frequency_label(runs: float | None) -> str:
    if runs is None:
        return "frequency unknown"
    if runs >= 15:
        return "daily"
    if runs >= 3:
        return "weekly"
    if runs >= 0.9:
        return "monthly"
    return "rarely"


def time_evidence(props: dict) -> dict:
    """How long one run takes, from the best evidence there is, and what that evidence is.

    In order of trust: the system log's own start and finish times; timings people took with the
    feed's timer; what people said when asked. The first with enough behind it is the one used.
    """
    stated = props.get("minutes_per_run")
    logged_runs = props.get("logged_minutes_runs") or 0
    logged = props.get("logged_minutes") if logged_runs >= A.MIN_LOGGED_RUNS else None
    by_person = props.get("timed_samples") or {}
    samples = [m for minutes in by_person.values() for m in minutes]
    timed = round(median(samples), 1) if len(samples) >= A.MIN_TIMED_SAMPLES else None
    if logged is not None:
        minutes, source = logged, "log"
    elif timed is not None:
        minutes, source = timed, "timed"
    else:
        minutes, source = stated, ("stated" if stated is not None else None)
    return {
        "minutes": minutes,
        "source": source,
        "stated": stated,
        "logged": logged,
        "logged_runs": logged_runs,
        "timed": timed,
        "timed_samples": len(samples),
        "timed_people": len([p for p, minutes in by_person.items() if minutes]),
    }


def hours_per_month(props: dict) -> float | None:
    runs, minutes = props.get("runs_per_month"), time_evidence(props)["minutes"]
    if runs is None or minutes is None:
        return None
    return round(runs * minutes / 60, 1)


def automation_score(props: dict) -> int | None:
    known = {k: props.get(k) for k in A.RUBRIC_GOOD if props.get(k) is not None}
    if len(known) < A.MIN_RUBRIC_ANSWERS:
        return None
    points = sum(1 for k, v in known.items() if v == A.RUBRIC_GOOD[k])
    return round(100 * points / len(known))


def missing_inputs(props: dict) -> list[str]:
    missing = []
    if props.get("runs_per_month") is None:
        missing.append("how often it happens")
    if time_evidence(props)["minutes"] is None:
        missing.append("how long it takes")
    answered = sum(1 for k in A.RUBRIC_GOOD if props.get(k) is not None)
    if answered < A.MIN_RUBRIC_ANSWERS:
        missing.append(f"{A.MIN_RUBRIC_ANSWERS - answered} more answers about the task")
    return missing


def blast_radius(g: Graph, task: Node) -> dict:
    down = g.downstream(task.id)
    teams = {g.props(task.id).get("department")} | {g.props(t.id).get("department") for t in down}
    teams.discard(None)
    return {
        "tasks": [t.name for t in down],
        "task_count": len(down),
        "team_count": len(teams),
        "label": f"{len(down)} task{'s' if len(down) != 1 else ''}, {len(teams)} team{'s' if len(teams) != 1 else ''}",
    }


def risk_label(score: int) -> str:
    if score < A.RISK_LOW_BELOW:
        return "low"
    if score < A.RISK_MEDIUM_BELOW:
        return "medium"
    return "high"


def fmea(g: Graph, task: Node, option: str) -> dict:
    props = g.props(task.id)
    down = len(g.downstream(task.id))
    severity = min(10, 3 + 2 * down + (2 if props.get("sign_off_required") else 0))

    record_rate = props.get("rework_rate_record")
    reported = props.get("exception_rate_reported")
    if record_rate is not None:
        occurrence = min(10, 1 + round(record_rate * 30))
    elif reported is not None:
        occurrence = min(10, 1 + round(reported * 5))
    else:
        occurrence = A.OCCURRENCE_UNKNOWN

    detection = A.DETECTION[props.get("error_tolerant")]
    if option == "assist":
        detection = max(1, detection - A.DETECTION_REVIEW_BONUS)
    elif option == "leave":
        detection = A.DETECTION_HUMAN

    score = severity * occurrence * detection
    return {"severity": severity, "occurrence": occurrence, "detection": detection,
            "score": score, "label": risk_label(score)}


LEAVE = {"share_freed": 0.0, "build_cost": 0, "run_cost": 0}


def option_numbers(g: Graph, task: Node, option: str, hours: float | None, rate: float | None, a: dict,
                   shadow: dict | None = None) -> dict:
    spec = a["options"].get(option, LEAVE)
    out = {
        "key": option,
        "label": A.OPTION_LABELS[option],
        "build_cost": spec["build_cost"],
        "run_cost": spec["run_cost"],
        "hours_freed": None,
        "error_cost": None,
        "payback_months": None,
        "npv": {},
        "risk": fmea(g, task, option),
    }
    if hours is None or rate is None:
        return out
    freed = round(hours * spec["share_freed"], 1)
    net = freed * rate - spec["run_cost"]
    out["hours_freed"] = freed
    # Cost of the automation's mistakes, once a shadow run has measured how often it is wrong.
    # Charged to full automation only: with review, a person is assumed to catch them.
    runs = g.props(task.id).get("runs_per_month")
    if option == "full" and shadow and shadow.get("cost_per_error") is not None and runs:
        out["error_cost"] = round(runs * shadow["error_rate"] * shadow["cost_per_error"])
        net -= out["error_cost"]
    if option != "leave":
        out["payback_months"] = math.ceil(spec["build_cost"] / net) if net > 0 else None
        monthly = a["annual_discount_rate"] / 12
        for horizon in A.NPV_HORIZONS_MONTHS:
            value = -spec["build_cost"] + sum(net / (1 + monthly) ** m for m in range(1, horizon + 1))
            out["npv"][str(horizon)] = round(value)
    return out


def recommend(props: dict, score: int | None, hours: float | None, options: dict, a: dict) -> dict:
    missing = missing_inputs(props)
    if options["assist"]["hours_freed"] is None and not missing:
        missing = ["a loaded hourly rate for the role"]
    if missing:
        return {"option": None, "reason": "Not enough answers yet. Still needed: " + ", ".join(missing) + "."}
    full, assist = options["full"], options["assist"]
    if props.get("sign_off_required"):
        return {"option": "leave", "reason": "A named person has to sign this off, so it stays with a person."}
    if score < a["score_leave_below"]:
        return {"option": "leave",
                "reason": "Too much of this task depends on judgment or unstructured inputs to automate yet."}
    if (score >= a["score_full_from"] and props.get("error_tolerant")
            and full["risk"]["score"] < a["risk_full_below"] and full["payback_months"]):
        return {"option": "full",
                "reason": f"Inputs are structured, the rules are explicit, mistakes are easy to spot, "
                          f"and it pays back in {full['payback_months']} months."}
    if assist["payback_months"]:
        return {"option": "assist",
                "reason": f"It frees {assist['hours_freed']} of {hours} hours a month and pays back in "
                          f"{assist['payback_months']} months, and a person still reviews each result."}
    return {"option": "leave", "reason": f"At {hours} hours a month it does not pay back the build cost."}


def time_conflicts(g: Graph) -> dict[str, list[str]]:
    """Where people's "which takes longer" answers contradict the minutes they gave."""
    out: dict[str, list[str]] = {}
    for e in g.edges_of("longer_than"):
        if e.status != "confirmed":
            continue
        longer = g.canon(e.props["longer"])
        shorter = g.canon(e.dst if e.props["longer"] == e.src else e.src)
        a, b = g.props(longer).get("minutes_per_run"), g.props(shorter).get("minutes_per_run")
        if a is not None and b is not None and a < b:
            names = (g.nodes[longer].name, g.nodes[shorter].name)
            text = f"People say “{names[0]}” takes longer than “{names[1]}”, but the minutes given say the opposite."
            out.setdefault(longer, []).append(text)
            out.setdefault(shorter, []).append(text)
    return out


def analyse_task(g: Graph, task: Node, a: dict | None = None, shadows: dict | None = None) -> dict:
    a = a or A.DEFAULTS
    shadow = (shadows or {}).get(task.id)
    props = g.props(task.id)
    role = g.role_of_task(task.id)
    rate = role.props.get("hourly_rate") if role else None
    hours = hours_per_month(props)
    time = time_evidence(props)
    score = automation_score(props)
    options = {key: option_numbers(g, task, key, hours, rate, a, shadow) for key in A.OPTION_LABELS}
    rec = recommend(props, score, hours, options, a)
    return {
        "id": task.id,
        "name": task.name,
        "also_called": g.also_called(task.id),
        "origin": props.get("origin"),
        "role": role.name if role else None,
        "department": props.get("department"),
        "system": props.get("system"),
        "frequency": frequency_label(props.get("runs_per_month")),
        "runs_per_month": props.get("runs_per_month"),
        "minutes_per_run": time["minutes"],  # the figure the hours rest on; `time` says where it came from
        "time": time,
        "hours_per_month": hours,
        "hourly_rate": rate,
        "score": score,
        "rework_rate_record": props.get("rework_rate_record"),
        "exception_rate_reported": props.get("exception_rate_reported"),
        "blast_radius": blast_radius(g, task),
        "single_person": bool(role and role.props.get("people") == 1),
        "outside_system": bool(props.get("outside_system")),
        "time_conflicts": time_conflicts(g).get(task.id, []),
        "shadow_run": shadow,
        "options": options,
        "recommendation": rec,
    }


def candidates(g: Graph, a: dict | None = None, shadows: dict | None = None) -> dict:
    rows = [analyse_task(g, t, a, shadows) for t in g.tasks()]
    rows.sort(key=lambda r: (r["score"] is None, -(r["score"] or 0), r["name"]))

    roles = []
    for role in g.roles():
        mine = [r for r in rows if r["role"] == role.name]
        if not mine:
            continue
        total = round(sum(r["hours_per_month"] or 0 for r in mine), 1)
        freed = 0.0
        for r in mine:
            option = r["recommendation"]["option"]
            if option in ("full", "assist"):
                freed += r["options"][option]["hours_freed"] or 0
        freed = round(freed, 1)
        left_over = [r["name"] for r in mine if r["recommendation"]["option"] in (None, "leave")]
        reviewed = [r["name"] for r in mine if r["recommendation"]["option"] == "assist"]
        people = role.props.get("people", 0)
        # Hours freed are not a saving while the leftover work has nobody else to hold it.
        if freed == 0:
            saving = "none"
        elif people <= 1 and (left_over or reviewed):
            saving = "not_counted"
        else:
            saving = "counted"
        roles.append({
            "role": role.name,
            "people": people,
            "hours_total": total,
            "hours_freed": freed,
            "left_over": left_over,
            "reviewed": reviewed,
            "saving": saving,
        })

    worth = [r for r in rows if r["recommendation"]["option"] in ("full", "assist")]
    return {
        "tasks": rows,
        "roles": roles,
        "summary": {
            "tasks_total": len(rows),
            "tasks_worth_automating": len(worth),
            "hours_freed": round(sum(r["options"][r["recommendation"]["option"]]["hours_freed"] or 0 for r in worth), 1),
            "roles_unowned": sum(1 for r in roles if r["saving"] == "not_counted"),
        },
    }


CAUSE_WORDS = {"missing": "information was missing", "wrong": "information was wrong",
               "late": "it arrived late", "other": "something else"}


def guide(g: Graph) -> list[dict]:
    """The process as someone outside the team would need it written down, in flow order."""
    level = g.flow_levels()
    live = [h for h in g.handoffs() if h.status != "disputed"]
    fed = {h.dst for h in live}
    # Tasks something feeds, in flow order. A task that starts a chain goes just before the
    # first step it feeds, so each chain reads together. Tasks tied to nothing go last.
    order = sorted((t for t in g.tasks() if t.id in fed), key=lambda t: (level[t.id], t.name))
    loose = []
    for t in sorted((t for t in g.tasks() if t.id not in fed), key=lambda t: t.name, reverse=True):
        targets = [i for i, o in enumerate(order) if any(h.src == t.id and h.dst == o.id for h in live)]
        if targets:
            order.insert(min(targets), t)
        else:
            loose.insert(0, t)
    steps = []
    for t in order + loose:
        props = g.props(t.id)
        causes = props.get("exception_causes") or {}
        steps.append({
            "id": t.id,
            "name": t.name,
            "also_called": g.also_called(t.id),
            "department": props.get("department"),
            "roles": [r.name for r in g.roles_of_task(t.id)],
            "system": props.get("system"),
            "frequency": frequency_label(props.get("runs_per_month")),
            "minutes_per_run": time_evidence(props)["minutes"],
            "comes_from": [{"task": g.nodes[h.src].name, "status": h.status} for h in g.handoffs_in(t.id) if h.status != "disputed"],
            "goes_to": [{"task": g.nodes[h.dst].name, "status": h.status} for h in g.handoffs_out(t.id) if h.status != "disputed"],
            "ends_here": bool(props.get("terminal")),
            "sign_off_required": props.get("sign_off_required"),
            "needs_judgment": props.get("needs_judgment"),
            "goes_wrong": [CAUSE_WORDS.get(c, c) for c, _ in sorted(causes.items(), key=lambda kv: -kv[1])],
            "only_one_person": bool(g.role_of_task(t.id) and g.role_of_task(t.id).props.get("people") == 1),
        })
    return steps


def process_map(g: Graph, people_answering: int, a: dict | None = None, shadows: dict | None = None) -> dict:
    level = g.flow_levels()
    analysed = {t.id: analyse_task(g, t, a, shadows) for t in g.tasks()}
    def freed(a: dict) -> float:
        return a["options"][a["recommendation"]["option"]]["hours_freed"] or 0

    scored = [a for a in analysed.values() if a["recommendation"]["option"] in ("full", "assist")]
    top = max(scored, key=freed)["id"] if scored else None
    linked = {(h.src, h.dst) for h in g.handoffs() if h.status != "disputed"}

    # Within a lane, tasks that hand off to each other come first, in flow order.
    chained = {x for a, b in linked if analysed[a]["department"] == analysed[b]["department"] for x in (a, b)}

    lanes: dict[str, list] = {}
    for t in sorted(g.tasks(), key=lambda t: (t.id not in chained, level[t.id], t.name)):
        a = analysed[t.id]
        lane = lanes.setdefault(a["department"] or "Unassigned", [])
        lane.append({
            "id": t.id,
            "name": t.name,
            "role": a["role"],
            "system": a["system"],
            "frequency": a["frequency"],
            "outside_system": a["outside_system"],
            "single_person": a["single_person"],
            "top_candidate": t.id == top,
            "added_by_person": a["origin"] == "reported",
            "also_called": a["also_called"],
            "follows_previous": bool(lane) and (lane[-1]["id"], t.id) in linked,
            "level": level[t.id],
        })
    ordered = sorted(lanes.items(), key=lambda item: (max(t["level"] for t in item[1]), item[0]))

    how = {
        "record": "Seen in the system log",
        "confirmed": "Both sides answered",
        "one_side": "One side answered, the other has a card waiting",
        "disputed": "The two sides disagree",
    }
    handoffs = []
    for h in g.handoffs():
        src, dst = g.nodes[h.src], g.nodes[h.dst]
        src_dept, dst_dept = g.props(h.src).get("department"), g.props(h.dst).get("department")
        handoffs.append({
            "from": src.name,
            "from_department": src_dept,
            "to": dst.name,
            "to_department": dst_dept,
            "status": h.status,
            "how_we_know": how[h.status],
            "cross_team": src_dept != dst_dept,
        })
    def pairs(kind: str, merged: str, waiting: str) -> list[dict]:
        return [{
            "a": g.nodes[e.src].name,
            "b": g.nodes[e.dst].name,
            "a_id": e.src,
            "b_id": e.dst,
            "merged": e.status == "confirmed",
            "status": "Separated again by an administrator" if e.props.get("separated_by")
            else {"confirmed": merged, "disputed": "People disagree, kept apart", "one_side": waiting}[e.status],
        } for e in g.edges_of("same_as") if g.nodes[e.src].type == kind]

    same_names = pairs("task", "Same work, shown as one", "Waiting on the other team")
    same_things = pairs("artifact", "Same thing, shown as one", "Waiting on a second person")
    cross = [h for h in handoffs if h["cross_team"]]

    return {
        "lanes": [{"department": d, "tasks": tasks} for d, tasks in ordered],
        "handoffs": handoffs,
        "same_names": same_names,
        "same_things": same_things,
        "stats": {
            "tasks_mapped": len(analysed),
            "cross_team_handoffs": len(cross),
            "cross_team_settled": sum(1 for h in cross if h["status"] in ("record", "confirmed")),
            "disputed": sum(1 for h in handoffs if h["status"] == "disputed"),
            "people_answering": people_answering,
            "people_total": len(g.people),
        },
    }
