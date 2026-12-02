"""The change log: what administrators did, in the order they did it."""
from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import AuditEntry, SessionToken

OWNER = "Owner"


def actor_of(who: SessionToken) -> str:
    return who.actor or OWNER


def record(session: Session, who: SessionToken | str, action: str, **detail) -> None:
    actor = who if isinstance(who, str) else actor_of(who)
    session.add(AuditEntry(actor=actor, action=action, detail=detail))
    session.commit()


def entries(session: Session, limit: int = 200) -> list[dict]:
    rows = session.scalars(select(AuditEntry).order_by(AuditEntry.id.desc()).limit(limit))
    return [{"at": r.at.isoformat(), "actor": r.actor, "action": r.action, "detail": r.detail} for r in rows]
