import os
from contextlib import asynccontextmanager
from datetime import datetime, timezone

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import analysis, assumptions, cards
from .db import Base, engine, get_session
from .graph import Graph
from .models import Answer, Person
from .seed_import import import_records, reset_schema

@asynccontextmanager
async def lifespan(_: FastAPI):
    Base.metadata.create_all(engine)
    yield


app = FastAPI(title="Org Atlas API", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=os.environ.get("ORG_ATLAS_CORS", "http://localhost:5173").split(","),
    allow_methods=["*"],
    allow_headers=["*"],
)


class AnswerIn(BaseModel):
    person_id: str
    card_key: str
    value: bool | str | None = None
    skip: bool = False


def _person(session: Session, person_id: str) -> Person:
    person = session.get(Person, person_id)
    if person is None:
        raise HTTPException(404, "No such person")
    return person


def _feed_state(session: Session, person: Person) -> dict:
    start = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    today = session.scalar(
        select(func.count()).select_from(Answer).where(Answer.person_id == person.id, Answer.created_at >= start)
    )
    card = cards.next_card(session, person)
    return {
        "card": card.public() if card else None,
        "progress": {"answered_today": today, "target": assumptions.DAILY_TARGET},
    }


@app.get("/api/people")
def people(session: Session = Depends(get_session)) -> list[dict]:
    g = Graph(session)
    return [
        {"id": p.id, "name": p.name, "role": g.nodes[p.role_id].name,
         "department": g.nodes[p.role_id].props.get("department")}
        for p in sorted(g.people.values(), key=lambda p: p.name)
    ]


@app.get("/api/feed/next")
def feed_next(person_id: str, session: Session = Depends(get_session)) -> dict:
    return _feed_state(session, _person(session, person_id))


@app.post("/api/feed/answer")
def feed_answer(body: AnswerIn, session: Session = Depends(get_session)) -> dict:
    person = _person(session, body.person_id)
    try:
        saved = cards.apply_answer(session, person, body.card_key, body.value, body.skip)
    except cards.CardNotAvailable:
        raise HTTPException(409, "That card is no longer available")
    except ValueError as err:
        raise HTTPException(422, str(err))
    return {"saved": saved, **_feed_state(session, person)}


@app.get("/api/process-map")
def process_map(session: Session = Depends(get_session)) -> dict:
    answering = session.scalar(select(func.count(func.distinct(Answer.person_id))))
    return analysis.process_map(Graph(session), answering or 0)


@app.get("/api/candidates")
def candidates(session: Session = Depends(get_session)) -> dict:
    return analysis.candidates(Graph(session))


@app.get("/api/candidates/{task_id}")
def candidate(task_id: str, session: Session = Depends(get_session)) -> dict:
    g = Graph(session)
    task = g.nodes.get(task_id)
    if task is None or task.type != "task":
        raise HTTPException(404, "No such task")
    return {**analysis.analyse_task(g, task), "checks": analysis.checks(g, task)}


@app.post("/api/admin/reset-sample")
def reset_sample(session: Session = Depends(get_session)) -> dict:
    """Wipe the database and reload the sample records. Off unless explicitly allowed."""
    if os.environ.get("ORG_ATLAS_ALLOW_RESET") != "1":
        raise HTTPException(403, "Reset is disabled. Set ORG_ATLAS_ALLOW_RESET=1 to allow it.")
    session.close()
    reset_schema()
    with Session(engine) as fresh:
        return import_records(fresh)
