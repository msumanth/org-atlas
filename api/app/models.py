"""The graph, stored as two tables.

Nodes: role, task, system, unit (a department), artifact (a "thing" a task
needs or produces) and decision (the sign-off on one task). Edges: see
EDGE_TYPES. People and their answers sit beside the graph, not in it: the
task is the unit of analysis, never the person.

Every node and edge carries when it was first written and last changed, and
an edge also when it was last agreed. Rows written before those columns
existed keep them empty: no time is made up.
"""
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, timezone

from sqlalchemy import DateTime, ForeignKey, String, UniqueConstraint, event, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base

NODE_TYPES = {"role", "task", "system", "unit", "artifact", "decision"}
# performs         Role -> Task
# hands_off_to     Task -> Task
# uses             Task -> System
# part_of          Role -> Unit
# requires         Task -> Artifact      the task cannot start without it
# produces         Task -> Artifact      the task creates or changes it
# approves         Role -> Decision      this role may say yes; props.up_to when there is a limit
# gates            Decision -> Task      the task waits for that sign-off
# accountable_for  Role -> Task          this role answers for the task when it goes wrong
# same_as          Task -> Task, or Artifact -> Artifact: two names for one thing
# longer_than      Task -> Task          which of two takes longer
EDGE_TYPES = {"performs", "hands_off_to", "uses", "part_of", "requires", "produces", "approves", "gates",
              "accountable_for", "same_as", "longer_than"}

# Where an edge stands.
#   record     seen in system records
#   one_side   reported by one person, waiting on the other side
#   confirmed  both sides agree (or a person confirmed what records suggested)
#   disputed   the two sides disagree
EDGE_STATUSES = {"record", "one_side", "confirmed", "disputed"}


def now() -> datetime:
    return datetime.now(timezone.utc)


class Node(Base):
    __tablename__ = "nodes"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    type: Mapped[str] = mapped_column(String, index=True)
    name: Mapped[str] = mapped_column(String)
    props: Mapped[dict] = mapped_column(JSONB, default=dict)
    created_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, default=now)
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, default=now, onupdate=now)


class Edge(Base):
    __tablename__ = "edges"
    __table_args__ = (UniqueConstraint("type", "src", "dst", name="uq_edge"),)

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    type: Mapped[str] = mapped_column(String, index=True)
    src: Mapped[str] = mapped_column(ForeignKey("nodes.id"), index=True)
    dst: Mapped[str] = mapped_column(ForeignKey("nodes.id"), index=True)
    props: Mapped[dict] = mapped_column(JSONB, default=dict)
    source: Mapped[str] = mapped_column(String)  # "record" or "answer"
    status: Mapped[str] = mapped_column(String)
    reported_by: Mapped[str | None] = mapped_column(String, nullable=True)
    confirmed_by: Mapped[str | None] = mapped_column(String, nullable=True)
    created_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, default=now)
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, default=now, onupdate=now)
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)  # last agreed


_housekeeping: ContextVar[bool] = ContextVar("housekeeping", default=False)


@event.listens_for(Edge.status, "set")
def _stamp_agreement(edge: Edge, value: str, _old, _initiator) -> None:
    """Every time an edge is set to confirmed, by whichever card, note when."""
    if value == "confirmed" and not _housekeeping.get():
        edge.confirmed_at = now()


def _keep_last_changed(_mapper, _connection, row) -> None:
    """During housekeeping, write "last changed" back as it is, so the column's on-update does not fire."""
    if _housekeeping.get():
        row.updated_at = type(row).__table__.c.updated_at


event.listen(Node, "before_update", _keep_last_changed)
event.listen(Edge, "before_update", _keep_last_changed)


@contextmanager
def no_new_dates(session):
    """For changes that are not something anyone said, such as taking a person's answers out.

    Inside, no fact's "last agreed" or "last changed" moves: what is left is as old as it was."""
    token = _housekeeping.set(True)
    try:
        yield
        session.flush()
    finally:
        _housekeeping.reset(token)


class Person(Base):
    __tablename__ = "people"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    name: Mapped[str] = mapped_column(String)
    role_id: Mapped[str] = mapped_column(ForeignKey("nodes.id"))


class Answer(Base):
    __tablename__ = "answers"
    __table_args__ = (UniqueConstraint("person_id", "card_key", name="uq_answer"),)

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    person_id: Mapped[str] = mapped_column(ForeignKey("people.id"), index=True)
    card_key: Mapped[str] = mapped_column(String)
    value: Mapped[dict] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Invite(Base):
    """A person's personal link. Only a hash of the link's token is stored."""
    __tablename__ = "invites"

    person_id: Mapped[str] = mapped_column(ForeignKey("people.id"), primary_key=True)
    token_hash: Mapped[str] = mapped_column(String, unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class SessionToken(Base):
    """A signed-in browser. Either a person's (person_id set) or an administrator's."""
    __tablename__ = "sessions"

    token_hash: Mapped[str] = mapped_column(String, primary_key=True)
    person_id: Mapped[str | None] = mapped_column(ForeignKey("people.id"), nullable=True, index=True)
    is_admin: Mapped[bool] = mapped_column(default=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    actor: Mapped[str | None] = mapped_column(String, nullable=True)  # which administrator; "Owner" for the main token


class Acknowledgement(Base):
    """That a person has read the current first-run notice."""
    __tablename__ = "acknowledgements"

    person_id: Mapped[str] = mapped_column(ForeignKey("people.id"), primary_key=True)
    notice_hash: Mapped[str] = mapped_column(String)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Setting(Base):
    """Things an administrator sets: assumptions, process name, notice text, sign-off."""
    __tablename__ = "settings"

    key: Mapped[str] = mapped_column(String, primary_key=True)
    value: Mapped[dict] = mapped_column(JSONB)


class Admin(Base):
    """A named administrator. Signs in with their own token; only its hash is stored."""
    __tablename__ = "admins"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String, unique=True)
    token_hash: Mapped[str] = mapped_column(String, unique=True)
    active: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class AuditEntry(Base):
    """One thing an administrator changed, and who did it. Never holds tokens, links or answers."""
    __tablename__ = "audit"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)
    actor: Mapped[str] = mapped_column(String)
    action: Mapped[str] = mapped_column(String)
    detail: Mapped[dict] = mapped_column(JSONB, default=dict)
