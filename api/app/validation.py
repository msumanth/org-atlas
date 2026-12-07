"""The five definition-of-done checks, with what the system can and cannot know about each.

1. Handoff agreement   computed from answers
2. Answers vs the log  computed, in three parts:
                       volume    each person's stated volume against their own logged volume
                       time      the time people gave against measured time, wherever a task has
                                 any: start and finish times in the log, or timings from the feed
                       workload  whether the time each person gave, at their logged volume, fits
                                 in a working month
                       A task with no measured time is not checked on time, and the page says so.
3. Walkthrough         recorded by an administrator after someone outside the team has tried to
                       follow one real case using only the process guide
4. Shadow run          recorded by an administrator: cases run beside the human, and how many differed
5. Finance sign-off    recorded on the Assumptions page
"""
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from . import assumptions
from .analysis import time_evidence
from .graph import Graph
from .settings import get_setting, set_setting

MIN_SHADOW_CASES = 30  # fewer than this and an error rate says little

# Stated volume is a bracket, not a number. Brackets are in runs per week.
VOLUME_BRACKETS = [
    ("0", "A few times a month or less", 0, 1),
    ("1", "About once a week up to once a day", 1, 5),
    ("2", "Several times a day", 5, 25),
    ("3", "Many times a day", 25, float("inf")),
]
WEEKS_PER_MONTH = 4.33
# Stated time is a bracket too: under 5 minutes, 5 to 15, 15 to 60, over an hour.
TIME_EDGES = (5, 15, 60)
TIME_SOURCES = {"log": "start and finish times in the log", "timed": "timings taken in the feed"}


def bracket_of(runs_per_month: float) -> int:
    weekly = runs_per_month / WEEKS_PER_MONTH
    for index, (_, _, low, high) in enumerate(VOLUME_BRACKETS):
        if low <= weekly < high or index == len(VOLUME_BRACKETS) - 1:
            return index
    return 0


def time_bracket(minutes: float) -> int:
    return sum(1 for edge in TIME_EDGES if minutes >= edge)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


# --- 1. handoffs ---------------------------------------------------------------------

def handoff_agreement(g: Graph) -> dict:
    reported = [h for h in g.handoffs() if h.edge.source == "answer"]
    confirmed = sum(1 for h in reported if h.status == "confirmed")
    disputed = sum(1 for h in reported if h.status == "disputed")
    waiting = sum(1 for h in reported if h.status == "one_side")
    answered = confirmed + disputed
    return {
        "from_records": sum(1 for h in g.handoffs() if h.status == "record"),
        "reported": len(reported),
        "confirmed": confirmed,
        "disputed": disputed,
        "waiting": waiting,
        "disagreement_rate": round(disputed / answered, 3) if answered else None,
        "open": [{"from": g.nodes[h.src].name, "to": g.nodes[h.dst].name, "status": h.status}
                 for h in reported if h.status != "confirmed"],
        "done": bool(reported) and waiting == 0 and disputed == 0,
    }


# --- 2. answers against the log ---------------------------------------------------------

def reconcile_task(g: Graph, task_id: str) -> dict | None:
    """One logged task: each person's stated volume against their own logged volume."""
    props = g.props(task_id)
    logged = props.get("runs_by_person") or {}
    if not logged:
        return None
    stated = props.get("volume_answers") or {}
    exact = close = off = 0
    for person_id, answer in stated.items():
        if person_id not in logged:
            continue
        gap = abs(int(answer) - bracket_of(logged[person_id]))
        exact += gap == 0
        close += gap == 1
        off += gap > 1
    return {
        "task_id": task_id,
        "task": g.nodes[task_id].name,
        "logged_runs_per_month": props.get("runs_per_month"),
        "people_in_log": len(logged),
        "people_answered": exact + close + off,
        "exact": exact,
        "close": close,
        "off": off,
        "rework_in_log": props.get("rework_rate_record"),
        "people_recalling_a_failure": props.get("exception_rate_reported"),
    }


def log_reconciliation(g: Graph) -> dict:
    rows = [r for r in (reconcile_task(g, t.id) for t in g.tasks()) if r]
    answered = sum(r["people_answered"] for r in rows)
    matching = sum(r["exact"] + r["close"] for r in rows)
    return {
        "tasks": rows,
        "answers": answered,
        "matching": matching,
        "match_rate": round(matching / answered, 3) if answered else None,
        "off": sum(r["off"] for r in rows),
        "has_log": bool(rows),
        "done": bool(rows) and answered > 0 and all(r["people_answered"] > 0 and r["off"] == 0 for r in rows),
    }


def time_reconciliation(g: Graph) -> dict:
    """Every task with measured time: the time each person gave against what was measured."""
    rows = []
    tasks = g.tasks()
    for task in tasks:
        props = g.props(task.id)
        evidence = time_evidence(props)
        if evidence["source"] not in TIME_SOURCES:
            continue
        exact = close = off = 0
        for stated in (props.get("duration_answers") or {}).values():
            gap = abs(time_bracket(stated) - time_bracket(evidence["minutes"]))
            exact += gap == 0
            close += gap == 1
            off += gap > 1
        rows.append({
            "task_id": task.id,
            "task": task.name,
            "source": evidence["source"],
            "measured_minutes": evidence["minutes"],
            "basis": (f"{evidence['logged_runs']} logged runs" if evidence["source"] == "log"
                      else f"{evidence['timed_samples']} timings from {evidence['timed_people']} "
                           f"{'person' if evidence['timed_people'] == 1 else 'people'}"),
            "stated_minutes": evidence["stated"],
            "people_answered": exact + close + off,
            "exact": exact,
            "close": close,
            "off": off,
        })
    return {
        "tasks": rows,
        "measured": len(rows),
        "of": len(tasks),
        "off": sum(r["off"] for r in rows),
        "done": all(r["off"] == 0 for r in rows),  # nothing measured contradicts what people said
    }


def workload(g: Graph, a: dict) -> dict:
    """The time each person gave, at their own logged volume, against a working month.

    Only logged tasks count, so a low share proves nothing: the rest of the job is not in the
    log. A share over 100% does prove something: the times given cannot all be right.
    """
    limit = a["working_hours_per_month"]
    people: dict[str, dict] = {}
    for task in g.tasks():
        props = g.props(task.id)
        given = props.get("duration_answers") or {}
        for person_id, runs in (props.get("runs_by_person") or {}).items():
            row = people.setdefault(person_id, {"tasks": 0, "unanswered": 0, "hours": 0.0})
            row["tasks"] += 1
            if person_id in given:
                row["hours"] += runs * given[person_id] / 60
            else:
                row["unanswered"] += 1
    rows = []
    for person_id, row in people.items():
        person = g.people.get(person_id)
        if person is None or row["tasks"] == row["unanswered"]:
            continue
        hours = round(row["hours"], 1)
        rows.append({
            "person": person.name,
            "role": g.nodes[person.role_id].name,
            "logged_tasks": row["tasks"],
            "unanswered": row["unanswered"],
            "stated_hours": hours,
            "share": round(hours / limit, 3),
            "over": hours > limit,
        })
    rows.sort(key=lambda r: -r["share"])
    return {"people": rows, "limit": limit, "over": sum(1 for r in rows if r["over"]),
            "done": not any(r["over"] for r in rows)}


# --- 3. walkthrough ------------------------------------------------------------------

def walkthroughs(session: Session) -> list[dict]:
    return list(get_setting(session, "walkthroughs") or [])


def record_walkthrough(session: Session, g: Graph, walker: str, case: str, stuck: list[str], notes: str) -> dict:
    walker, case, notes = walker.strip(), case.strip(), notes.strip()
    if not walker:
        raise ValueError("Say who did the walkthrough.")
    if not case:
        raise ValueError("Say which real case they followed.")
    known = {t.id for t in g.tasks()}
    if any(task_id not in known for task_id in stuck):
        raise ValueError("One of the steps is not a task in this process.")
    entry = {"walker": walker[:120], "case": case[:120], "stuck": sorted(set(stuck)), "notes": notes[:2000], "at": _now()}
    set_setting(session, "walkthroughs", walkthroughs(session) + [entry])
    session.commit()
    return entry


# --- 4. shadow runs ------------------------------------------------------------------

def shadow_runs(session: Session) -> dict[str, dict]:
    return dict(get_setting(session, "shadow_runs") or {})


def record_shadow_run(session: Session, g: Graph, task_id: str, cases: int, differences: int,
                      cost_per_error: float | None, period: str, notes: str) -> dict:
    if task_id not in {t.id for t in g.tasks()}:
        raise KeyError(task_id)
    if cases < 1:
        raise ValueError("A shadow run needs at least one case.")
    if not 0 <= differences <= cases:
        raise ValueError("Cases that differed must be between 0 and the number of cases.")
    if cost_per_error is not None and cost_per_error < 0:
        raise ValueError("Cost per error cannot be negative.")
    entry = {"cases": cases, "differences": differences, "error_rate": round(differences / cases, 4),
             "cost_per_error": cost_per_error, "period": period.strip()[:120], "notes": notes.strip()[:2000], "at": _now()}
    runs = shadow_runs(session)
    runs[task_id] = entry
    set_setting(session, "shadow_runs", runs)
    session.commit()
    return entry


# --- per task and for the whole process -------------------------------------------------

def task_checks(g: Graph, task_id: str, signoff: dict | None, walks: list[dict], shadows: dict[str, dict]) -> list[dict]:
    touching = g.handoffs_out(task_id) + g.handoffs_in(task_id)
    open_edges = [h for h in touching if h.status in ("one_side", "disputed")]
    agreement = "No handoffs yet" if not touching else f"{len(open_edges)} open" if open_edges else "Passed"

    rec = reconcile_task(g, task_id)
    if rec is None:
        reconcile, reconciled = "Not in any log", False
    elif rec["people_answered"] == 0:
        reconcile, reconciled = "Nobody asked yet", False
    else:
        ok = rec["exact"] + rec["close"]
        reconcile = f"Stated volume matches the log for {ok} of {rec['people_answered']}"
        reconciled = rec["off"] == 0
    timed = next((r for r in time_reconciliation(g)["tasks"] if r["task_id"] == g.canon(task_id)), None)
    if timed is None:
        reconcile += "; time not measured"
    elif timed["people_answered"]:
        reconcile += (f"; stated time matches the measured {timed['measured_minutes']:g} minutes for "
                      f"{timed['exact'] + timed['close']} of {timed['people_answered']}")
        reconciled = reconciled and timed["off"] == 0
    else:
        reconcile += f"; time measured at {timed['measured_minutes']:g} minutes, nobody has given theirs"

    last = walks[-1] if walks else None
    if last is None:
        walk, walked = "Not started", False
    elif task_id in last["stuck"]:
        walk, walked = f"Got stuck here on {last['at'][:10]}", False
    else:
        walk, walked = f"Followed by {last['walker']} on {last['at'][:10]}", not last["stuck"]

    shadow = shadows.get(task_id)
    if shadow is None:
        run, ran = "Not started", False
    else:
        run = f"{round(shadow['error_rate'] * 100, 1)}% differed over {shadow['cases']} cases"
        ran = shadow["cases"] >= MIN_SHADOW_CASES
        if not ran:
            run += f" (too few: needs {MIN_SHADOW_CASES})"

    return [
        {"name": "Both sides agree on handoffs", "status": agreement, "done": agreement == "Passed"},
        {"name": "Answers match the system log", "status": reconcile, "done": reconciled},
        {"name": "Outsider can follow the map", "status": walk, "done": walked},
        {"name": "Shadow run error rate", "status": run, "done": ran},
        {"name": "Finance signed off costs",
         "status": f"Signed off by {signoff['name']} on {signoff['at'][:10]}" if signoff else "Waiting",
         "done": bool(signoff)},
    ]


def overview(session: Session, g: Graph) -> dict:
    walks, shadows = walkthroughs(session), shadow_runs(session)
    volume, time = log_reconciliation(g), time_reconciliation(g)
    load = workload(g, assumptions.load(session))
    names = {t.id: t.name for t in g.tasks()}
    last = walks[-1] if walks else None
    return {
        "handoffs": handoff_agreement(g),
        "reconciliation": volume,
        "time": time,
        "workload": load,
        # Check 2 as a whole: volume matches, and nothing measured or counted contradicts the times given.
        "answers_vs_log_done": volume["done"] and time["done"] and load["done"],
        "walkthroughs": [{**w, "stuck_names": [names.get(t, t) for t in w["stuck"]]} for w in reversed(walks)],
        "walkthrough_done": bool(last) and not last["stuck"],
        "shadow_runs": [{"task_id": t, "task": names.get(t, t), **s, "enough": s["cases"] >= MIN_SHADOW_CASES}
                        for t, s in shadows.items()],
        "min_shadow_cases": MIN_SHADOW_CASES,
        "signoff": get_setting(session, "finance_signoff"),
        "tasks": [{"id": t, "name": n} for t, n in sorted(names.items(), key=lambda kv: kv[1])],
    }
