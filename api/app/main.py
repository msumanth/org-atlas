import json
from contextlib import asynccontextmanager
from datetime import datetime, timezone

from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, Response, UploadFile, Query
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import __version__, ai, analysis, assist, assumptions, audit, auth, cards, privacy, report, signoff, validation
from .db import get_session
from .migrate import migrate
from .graph import Graph
from .importer import FIELDS, read_csv
from .models import Acknowledgement, Admin, Answer, Edge, Invite, Node, Person, SessionToken
from .seed_import import ImportProblem, build_graph, import_records
from .settings import NOTICE_PLACEHOLDER, get_setting, notice_hash, notice_text, process_info, set_setting

MAX_UPLOAD_BYTES = 50 * 1024 * 1024


@asynccontextmanager
async def lifespan(_: FastAPI):
    migrate()
    yield


# Served on the same origin as the web app (nginx in Docker, the Vite proxy in
# development), so no cross-origin access is enabled.
app = FastAPI(title="Org Atlas API", version=__version__, lifespan=lifespan)


# --- session ------------------------------------------------------------------

class TokenIn(BaseModel):
    token: str


def _acknowledged(session: Session, person: Person) -> bool:
    ack = session.get(Acknowledgement, person.id)
    return ack is not None and ack.notice_hash == notice_hash(notice_text(session))


@app.get("/api/me")
def me(who: SessionToken | None = Depends(auth.current), session: Session = Depends(get_session)) -> dict:
    process = process_info(session)
    if who is None:
        return {"kind": None, "process": process}
    if who.is_admin:
        actor = audit.actor_of(who)
        return {"kind": "admin", "name": actor, "owner": actor == auth.OWNER, "process": process}
    person = session.get(Person, who.person_id)
    role = session.get(Node, person.role_id)
    return {"kind": "person", "name": person.name, "role": role.name, "process": process,
            "notice_required": not _acknowledged(session, person)}


@app.post("/api/session/join")
def join(body: TokenIn, response: Response, session: Session = Depends(get_session)) -> dict:
    person = auth.person_for_invite(session, body.token)
    if person is None:
        raise HTTPException(401, "This link is not valid any more. Ask for a new one.")
    auth.start_session(session, response, person)
    return {"ok": True}


@app.post("/api/session/admin")
def admin_sign_in(body: TokenIn, response: Response, session: Session = Depends(get_session)) -> dict:
    if auth.sign_in_paused():
        raise HTTPException(429, "Too many wrong tokens. Administrator sign-in is paused for a few minutes.")
    actor = auth.admin_for_token(session, body.token)
    if actor is None:
        if auth.note_wrong_token():
            audit.record(session, "Nobody signed in", "administrator sign-in paused after repeated wrong tokens",
                         wrong_tokens=auth.MAX_FAILED, minutes=int(auth.FAILED_WINDOW // 60))
        raise HTTPException(401, "That is not an administrator token.")
    auth.start_session(session, response, actor=actor)
    audit.record(session, actor, "signed in")
    return {"ok": True}


@app.post("/api/session/logout")
def logout(request: Request, response: Response, session: Session = Depends(get_session)) -> dict:
    auth.end_session(session, request, response)
    return {"ok": True}


# --- first-run notice -----------------------------------------------------------

@app.get("/api/notice")
def notice(person: Person = Depends(auth.require_person), session: Session = Depends(get_session)) -> dict:
    return {"text": notice_text(session), "acknowledged": _acknowledged(session, person)}


@app.post("/api/notice/ack")
def acknowledge(person: Person = Depends(auth.require_person), session: Session = Depends(get_session)) -> dict:
    current = notice_hash(notice_text(session))
    ack = session.get(Acknowledgement, person.id)
    if ack is None:
        session.add(Acknowledgement(person_id=person.id, notice_hash=current))
    else:
        ack.notice_hash = current
        ack.at = datetime.now(timezone.utc)
    session.commit()
    return {"ok": True}


# --- feed (a signed-in person, answering as themselves) ---------------------------

class AnswerIn(BaseModel):
    card_key: str
    value: bool | float | str | None = None  # a number only for a timer card: minutes
    skip: bool = False
    later: list[str] = []  # timer cards put off for now, so the next card is not one of them


def _reader(person: Person = Depends(auth.require_person), session: Session = Depends(get_session)) -> Person:
    if not _acknowledged(session, person):
        raise HTTPException(428, "Read the notice first.")
    return person


def _feed_state(session: Session, person: Person, later: list[str] = (), timing: str | None = None) -> dict:
    start = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    today = session.scalar(
        select(func.count()).select_from(Answer).where(Answer.person_id == person.id, Answer.created_at >= start)
    )
    card, waiting = cards.next_card(session, person, set(later), timing)
    return {
        "card": card.public() if card else None,
        "timers_waiting": waiting,
        "progress": {"answered_today": today, "target": int(assumptions.load(session)["daily_target"])},
    }


@app.get("/api/feed/next")
def feed_next(later: list[str] = Query(default=[]), timing: str | None = None,
              person: Person = Depends(_reader), session: Session = Depends(get_session)) -> dict:
    return _feed_state(session, person, later, timing)


@app.post("/api/feed/answer")
def feed_answer(body: AnswerIn, person: Person = Depends(_reader), session: Session = Depends(get_session)) -> dict:
    try:
        saved = cards.apply_answer(session, person, body.card_key, body.value, body.skip)
    except cards.CardNotAvailable:
        raise HTTPException(409, "That card is no longer available")
    except ValueError as err:
        raise HTTPException(422, str(err))
    return {"saved": saved, **_feed_state(session, person, body.later)}


# --- results (administrators only) -------------------------------------------------

@app.get("/api/process-map", dependencies=[Depends(auth.require_admin)])
def process_map(session: Session = Depends(get_session)) -> dict:
    answering = session.scalar(select(func.count(func.distinct(Answer.person_id))))
    return analysis.process_map(Graph(session), answering or 0, assumptions.load(session), validation.shadow_runs(session))


@app.get("/api/candidates", dependencies=[Depends(auth.require_admin)])
def candidates(session: Session = Depends(get_session)) -> dict:
    return analysis.candidates(Graph(session), assumptions.load(session), validation.shadow_runs(session))


def _candidate(session: Session, task_id: str) -> dict:
    g = Graph(session)
    task = g.nodes.get(task_id)
    if task is None or task.type != "task" or g.canon(task_id) != task_id:
        raise HTTPException(404, "No such task")
    shadows = validation.shadow_runs(session)
    a = assumptions.load(session)
    return {**analysis.analyse_task(g, task, a, shadows),
            "checks": validation.task_checks(g, task_id, get_setting(session, "finance_signoff"),
                                             validation.walkthroughs(session), shadows),
            "facts": signoff.facts(g, task_id, a),
            "spec": assist.spec_for(session, task_id)}


@app.get("/api/candidates/{task_id}", dependencies=[Depends(auth.require_admin)])
def candidate(task_id: str, session: Session = Depends(get_session)) -> dict:
    return _candidate(session, task_id)


# --- validation and reports (administrators only) ------------------------------------

def _markdown(text: str, filename: str) -> PlainTextResponse:
    return PlainTextResponse(text, media_type="text/markdown; charset=utf-8",
                             headers={"Content-Disposition": f'attachment; filename="{filename}"'})


def _filename(*parts: str) -> str:
    import re

    return "-".join(re.sub(r"[^a-z0-9]+", "-", p.lower()).strip("-") for p in parts) + ".md"


@app.get("/api/validation", dependencies=[Depends(auth.require_admin)])
def validation_overview(session: Session = Depends(get_session)) -> dict:
    return validation.overview(session, Graph(session))


class WalkthroughIn(BaseModel):
    walker: str
    case: str
    stuck: list[str] = []
    notes: str = ""


@app.post("/api/admin/walkthroughs")
def record_walkthrough(body: WalkthroughIn, who: SessionToken = Depends(auth.require_admin),
                       session: Session = Depends(get_session)) -> dict:
    try:
        entry = validation.record_walkthrough(session, Graph(session), body.walker, body.case, body.stuck, body.notes)
    except ValueError as err:
        raise HTTPException(422, str(err))
    audit.record(session, who, "recorded a walkthrough", walker=entry["walker"], case=entry["case"], stuck=len(entry["stuck"]))
    return entry


class ShadowIn(BaseModel):
    cases: int
    differences: int
    cost_per_error: float | None = None
    period: str = ""
    notes: str = ""


@app.post("/api/admin/shadow-runs/{task_id}")
def record_shadow_run(task_id: str, body: ShadowIn, who: SessionToken = Depends(auth.require_admin),
                      session: Session = Depends(get_session)) -> dict:
    g = Graph(session)
    try:
        entry = validation.record_shadow_run(session, g, task_id, body.cases, body.differences,
                                             body.cost_per_error, body.period, body.notes)
    except KeyError:
        raise HTTPException(404, "No such task")
    except ValueError as err:
        raise HTTPException(422, str(err))
    audit.record(session, who, "recorded a shadow run", task=g.nodes[task_id].name, cases=entry["cases"],
                 differences=entry["differences"])
    return entry


@app.get("/api/guide", dependencies=[Depends(auth.require_admin)])
def guide(session: Session = Depends(get_session)) -> dict:
    return {"steps": analysis.guide(Graph(session))}


@app.get("/api/guide.md", dependencies=[Depends(auth.require_admin)])
def guide_markdown(session: Session = Depends(get_session)) -> PlainTextResponse:
    process = process_info(session)
    return _markdown(report.guide_markdown(analysis.guide(Graph(session)), process), _filename(process["name"], "guide"))


@app.get("/api/report.md", dependencies=[Depends(auth.require_admin)])
def process_report(session: Session = Depends(get_session)) -> PlainTextResponse:
    g, process = Graph(session), process_info(session)
    data = analysis.candidates(g, assumptions.load(session), validation.shadow_runs(session))
    return _markdown(report.process_report(data, validation.overview(session, g), process), _filename(process["name"], "report"))


@app.get("/api/candidates/{task_id}/report.md", dependencies=[Depends(auth.require_admin)])
def task_report(task_id: str, session: Session = Depends(get_session)) -> PlainTextResponse:
    task, process = _candidate(session, task_id), process_info(session)
    return _markdown(report.task_report(task, process), _filename(process["name"], task["name"]))


# --- administration ----------------------------------------------------------------

@app.get("/api/admin/people", dependencies=[Depends(auth.require_admin)])
def admin_people(session: Session = Depends(get_session)) -> dict:
    g = Graph(session)
    stats = {pid: (n, last) for pid, n, last in session.execute(
        select(Answer.person_id, func.count(), func.max(Answer.created_at)).group_by(Answer.person_id))}
    invites = {i.person_id: i for i in session.scalars(select(Invite))}
    current = notice_hash(notice_text(session))
    acked = {a.person_id for a in session.scalars(select(Acknowledgement)) if a.notice_hash == current}
    people = []
    for p in sorted(g.people.values(), key=lambda p: p.name):
        role = g.nodes[p.role_id]
        count, last = stats.get(p.id, (0, None))
        people.append({
            "id": p.id, "name": p.name, "role": role.name, "department": role.props.get("department"),
            "answers": count, "last_answer": last.isoformat() if last else None,
            "link_created": invites[p.id].created_at.isoformat() if p.id in invites else None,
            "read_notice": p.id in acked,
        })
    text = notice_text(session)
    return {"people": people, "notice": text, "notice_is_placeholder": text == NOTICE_PLACEHOLDER}


@app.post("/api/admin/people/{person_id}/link")
def admin_make_link(person_id: str, who: SessionToken = Depends(auth.require_admin),
                    session: Session = Depends(get_session)) -> dict:
    person = session.get(Person, person_id)
    if person is None:
        raise HTTPException(404, "No such person")
    token = auth.create_invite(session, person)
    audit.record(session, who, "created a personal link", person=person.name)
    return {"token": token}


@app.get("/api/admin/people/{person_id}/data")
def admin_person_data(person_id: str, who: SessionToken = Depends(auth.require_admin),
                      session: Session = Depends(get_session)) -> Response:
    """Everything this person has answered, as a file."""
    person = session.get(Person, person_id)
    if person is None:
        raise HTTPException(404, "No such person")
    data = privacy.export_person(session, person)
    audit.record(session, who, "downloaded a person's answers", person=person.name)
    return Response(json.dumps(data, indent=2, ensure_ascii=False), media_type="application/json",
                    headers={"Content-Disposition": f'attachment; filename="{_filename("answers", person.name)[:-3]}.json"'})


@app.post("/api/admin/people/{person_id}/forget")
def admin_forget_person(person_id: str, who: SessionToken = Depends(auth.require_admin),
                        session: Session = Depends(get_session)) -> dict:
    """Delete everything this person answered and take their votes out of the map."""
    person = session.get(Person, person_id)
    if person is None:
        raise HTTPException(404, "No such person")
    result = privacy.forget_person(session, person)
    audit.record(session, who, "deleted a person's answers", person=person.name, **result)
    return result


class NoticeIn(BaseModel):
    text: str


@app.put("/api/admin/notice")
def admin_set_notice(body: NoticeIn, who: SessionToken = Depends(auth.require_admin),
                     session: Session = Depends(get_session)) -> dict:
    text = body.text.strip()
    if not text:
        raise HTTPException(422, "The notice cannot be empty.")
    set_setting(session, "notice", text)  # a changed notice has to be read again by everyone
    session.commit()
    audit.record(session, who, "changed the first-run notice", length=len(text))
    return {"ok": True}


class AssumptionsIn(BaseModel):
    assumptions: dict
    rates: dict[str, float | None] = {}


def _changes(before: dict, after: dict, prefix: str = "") -> dict:
    """What differs between two nested settings, as {"a.b": [was, now]}."""
    out: dict = {}
    for key in sorted(set(before) | set(after)):
        was, now = before.get(key), after.get(key)
        if isinstance(was, dict) and isinstance(now, dict):
            out.update(_changes(was, now, f"{prefix}{key}."))
        elif was != now:
            out[f"{prefix}{key}"] = [was, now]
    return out


def _assumptions_view(session: Session) -> dict:
    g = Graph(session)
    return {
        "assumptions": assumptions.load(session),
        "defaults": assumptions.DEFAULTS,
        "roles": [{"id": r.id, "name": r.name, "people": r.props.get("people", 0),
                   "hourly_rate": r.props.get("hourly_rate")} for r in g.roles()],
        "signoff": get_setting(session, "finance_signoff"),
    }


@app.get("/api/admin/assumptions", dependencies=[Depends(auth.require_admin)])
def admin_assumptions(session: Session = Depends(get_session)) -> dict:
    return _assumptions_view(session)


@app.put("/api/admin/assumptions")
def admin_save_assumptions(body: AssumptionsIn, who: SessionToken = Depends(auth.require_admin),
                           session: Session = Depends(get_session)) -> dict:
    before = assumptions.load(session)
    try:
        cleaned = assumptions.validate(body.assumptions)
    except ValueError as err:
        raise HTTPException(422, str(err))
    for role_id, rate in body.rates.items():
        role = session.get(Node, role_id)
        if role is None or role.type != "role":
            raise HTTPException(422, f"No such role: {role_id}")
        if rate is not None and rate < 0:
            raise HTTPException(422, f"The rate for {role.name} cannot be negative.")
        props = dict(role.props)
        if rate is None:
            props.pop("hourly_rate", None)
        else:
            props["hourly_rate"] = rate
        role.props = props
    set_setting(session, "assumptions", cleaned)
    set_setting(session, "finance_signoff", None)  # changed numbers need signing off again
    session.commit()
    audit.record(session, who, "changed the assumptions", changed=_changes(before, cleaned),
                 rates_changed=sorted(body.rates))
    return _assumptions_view(session)


class SignoffIn(BaseModel):
    name: str


@app.post("/api/admin/assumptions/signoff")
def admin_signoff(body: SignoffIn, who: SessionToken = Depends(auth.require_admin),
                  session: Session = Depends(get_session)) -> dict:
    name = body.name.strip()
    if not name:
        raise HTTPException(422, "Give the name of the person signing off.")
    set_setting(session, "finance_signoff", {"name": name, "at": datetime.now(timezone.utc).isoformat()})
    session.commit()
    audit.record(session, who, "recorded Finance sign-off", signed_by=name)
    return _assumptions_view(session)


@app.get("/api/admin/import/fields", dependencies=[Depends(auth.require_admin)])
def admin_import_fields() -> dict:
    return {kind: [{"field": f, "required": r} for f, r in fields] for kind, fields in FIELDS.items()}


@app.post("/api/admin/import")
async def admin_import(
    process_name: str = Form(...),
    mapping: str = Form("{}"),
    dayfirst: bool = Form(False),
    mode: str = Form("replace"),
    who: SessionToken = Depends(auth.require_admin),
    org_chart: UploadFile = File(...),
    event_log: UploadFile | None = File(None),
    sop_tasks: UploadFile | None = File(None),
    loaded_cost: UploadFile | None = File(None),
    session: Session = Depends(get_session),
) -> dict:
    """Load what these files describe. mode "replace" starts again; "update" keeps answers and links."""
    name = process_name.strip()
    if not name:
        raise HTTPException(422, {"errors": ["Give the process a name."]})
    try:
        maps = json.loads(mapping)
    except json.JSONDecodeError:
        raise HTTPException(422, {"errors": ["The column mapping could not be read."]})

    rows: dict[str, list[dict]] = {}
    warnings: list[str] = []
    errors: list[str] = []
    for kind, upload in (("org_chart", org_chart), ("event_log", event_log),
                         ("sop_tasks", sop_tasks), ("loaded_cost", loaded_cost)):
        if upload is None:
            continue
        data = await upload.read()
        if len(data) > MAX_UPLOAD_BYTES:
            errors.append(f"{upload.filename} is larger than {MAX_UPLOAD_BYTES // (1024 * 1024)} MB.")
            continue
        try:
            rows[kind], notes = read_csv(data, kind, maps.get(kind), dayfirst)
            warnings += notes
        except ImportProblem as problem:
            errors += problem.errors
    if errors:
        raise HTTPException(422, {"errors": errors})
    try:
        summary, notes = build_graph(session, rows, name, sample=False, mode=mode)
    except ImportProblem as problem:
        session.rollback()
        raise HTTPException(422, {"errors": problem.errors})
    audit.record(session, who, "imported records", process=name, mode=mode, **summary)
    return {"summary": summary, "warnings": warnings + notes}


@app.post("/api/admin/load-sample")
def admin_load_sample(who: SessionToken = Depends(auth.require_admin), session: Session = Depends(get_session)) -> dict:
    """Replace the graph and all answers with the invented sample."""
    summary = import_records(session)
    audit.record(session, who, "loaded the sample, replacing everything")
    return {"summary": summary, "warnings": []}


# --- language model (optional; see ai.py and assist.py) -------------------------------

def _ai_call(run):
    """Run something that calls the model, turning its failures into answers an administrator can read."""
    try:
        return run()
    except ai.AIUnavailable as problem:
        raise HTTPException(503, str(problem))
    except KeyError:
        raise HTTPException(404, "No such task")


@app.get("/api/admin/ai", dependencies=[Depends(auth.require_admin)])
def admin_ai(session: Session = Depends(get_session)) -> dict:
    g = Graph(session)
    return {
        **ai.describe(),
        "tasks": [{"id": t.id, "name": t.name} for t in g.tasks()],
        "wording": assist.list_wording(session),
        "pairs": assist.list_pairs(session),
    }


class TaskIn(BaseModel):
    task_id: str


@app.post("/api/admin/ai/wording/propose")
def admin_ai_propose(body: TaskIn, who: SessionToken = Depends(auth.require_admin),
                     session: Session = Depends(get_session)) -> dict:
    counts = _ai_call(lambda: assist.propose_wording(session, body.task_id))
    audit.record(session, who, "asked the model for card wording", task=body.task_id, **counts)
    return counts


class DecideIn(BaseModel):
    keys: list[str]
    decision: str


@app.post("/api/admin/ai/wording/decide")
def admin_ai_decide(body: DecideIn, who: SessionToken = Depends(auth.require_admin),
                    session: Session = Depends(get_session)) -> dict:
    try:
        changed = assist.decide_wording(session, body.keys, body.decision)
    except ValueError as err:
        raise HTTPException(422, str(err))
    audit.record(session, who, f"{body.decision} card wording", cards=body.keys[:50], changed=changed)
    return {"changed": changed}


@app.post("/api/admin/ai/pairs/suggest")
def admin_ai_pairs(who: SessionToken = Depends(auth.require_admin), session: Session = Depends(get_session)) -> dict:
    added = _ai_call(lambda: assist.suggest_pairs(session))
    audit.record(session, who, "asked the model for same-work pairs", added=added)
    return {"added": added}


class PairIn(BaseModel):
    a: str
    b: str


@app.post("/api/admin/ai/pairs/dismiss")
def admin_ai_dismiss(body: PairIn, who: SessionToken = Depends(auth.require_admin),
                     session: Session = Depends(get_session)) -> dict:
    dismissed = assist.dismiss_pair(session, body.a, body.b)
    if dismissed:
        audit.record(session, who, "dismissed a suggested pair", a=body.a, b=body.b)
    return {"dismissed": dismissed}


@app.post("/api/admin/candidates/{task_id}/spec")
def admin_ai_spec(task_id: str, who: SessionToken = Depends(auth.require_admin),
                  session: Session = Depends(get_session)) -> dict:
    spec = _ai_call(lambda: assist.draft_spec(session, task_id))
    audit.record(session, who, "asked the model for an automation outline", task=task_id)
    return spec


# --- hardening: administrators, the change log, undoing a merge ------------------------

@app.get("/api/admin/audit", dependencies=[Depends(auth.require_admin)])
def admin_audit(limit: int = 200, session: Session = Depends(get_session)) -> dict:
    return {"entries": audit.entries(session, max(1, min(limit, 1000)))}


@app.get("/api/admin/admins", dependencies=[Depends(auth.require_owner)])
def admin_list_admins(session: Session = Depends(get_session)) -> dict:
    rows = session.scalars(select(Admin).order_by(Admin.name))
    return {"admins": [{"id": a.id, "name": a.name, "active": a.active, "created": a.created_at.isoformat()} for a in rows]}


class NameIn(BaseModel):
    name: str


@app.post("/api/admin/admins")
def admin_create_admin(body: NameIn, who: SessionToken = Depends(auth.require_owner),
                       session: Session = Depends(get_session)) -> dict:
    try:
        token = auth.create_admin(session, body.name)
    except ValueError as err:
        raise HTTPException(422, str(err))
    audit.record(session, who, "added an administrator", name=" ".join(body.name.split()))
    return {"token": token}


@app.post("/api/admin/admins/{admin_id}/revoke")
def admin_revoke_admin(admin_id: int, who: SessionToken = Depends(auth.require_owner),
                       session: Session = Depends(get_session)) -> dict:
    name = auth.revoke_admin(session, admin_id)
    if name is None:
        raise HTTPException(404, "No such active administrator")
    audit.record(session, who, "removed an administrator", name=name)
    return {"ok": True}


@app.post("/api/admin/same-names/separate")
def admin_separate(body: PairIn, who: SessionToken = Depends(auth.require_admin),
                   session: Session = Depends(get_session)) -> dict:
    """Undo a merge: treat two names people said were the same work as different again."""
    first, second = sorted((body.a, body.b))
    edge = session.scalar(select(Edge).where(Edge.type == "same_as", Edge.src == first, Edge.dst == second))
    if edge is None or edge.status != "confirmed":
        raise HTTPException(404, "Those two are not merged.")
    edge.status = "disputed"
    edge.props = {**edge.props, "separated_by": audit.actor_of(who)}
    session.commit()
    signoff.sync(session, Graph(session))  # two tasks again: each has its own sign-off, or none
    session.commit()
    names = [session.get(Node, first).name, session.get(Node, second).name]
    audit.record(session, who, "separated two merged names", names=names)
    return {"ok": True}
