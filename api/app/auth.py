"""Who is asking.

Respondents sign in by opening a personal link. The link carries a random
token; only its hash is stored, so the database cannot be used to rebuild a
link. The owner signs in with the token in ORG_ATLAS_ADMIN_TOKEN; other
administrators with a token the owner created for them, also stored as a hash.
Either way the browser gets an HttpOnly cookie holding a session token,
again stored only as a hash.
"""
import hashlib
import hmac
import os
import secrets
import time
from collections import deque
from datetime import datetime, timedelta, timezone

from fastapi import Depends, HTTPException, Request, Response
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from .db import get_session
from .models import Admin, Invite, Person, SessionToken

OWNER = "Owner"

COOKIE = "org_atlas_session"
PERSON_SESSION = timedelta(days=30)
ADMIN_SESSION = timedelta(hours=12)


# Wrong administrator tokens, by when they were tried. Kept in memory: one API process is assumed.
MAX_FAILED, FAILED_WINDOW = 10, 300.0
FAILED: deque[float] = deque()
_now = time.monotonic


def sign_in_paused() -> bool:
    """True after too many wrong administrator tokens in a few minutes, from anyone."""
    while FAILED and FAILED[0] < _now() - FAILED_WINDOW:
        FAILED.popleft()
    return len(FAILED) >= MAX_FAILED


def note_wrong_token() -> bool:
    """Count a wrong token. True if this one is what paused sign-in."""
    FAILED.append(_now())
    return len(FAILED) == MAX_FAILED


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def create_invite(session: Session, person: Person) -> str:
    """Make (or replace) a person's link. Replacing signs them out everywhere."""
    token = secrets.token_urlsafe(32)
    session.execute(delete(SessionToken).where(SessionToken.person_id == person.id))
    invite = session.get(Invite, person.id)
    if invite is None:
        session.add(Invite(person_id=person.id, token_hash=_hash(token)))
    else:
        invite.token_hash = _hash(token)
        invite.created_at = datetime.now(timezone.utc)
    session.commit()
    return token


def person_for_invite(session: Session, token: str) -> Person | None:
    invite = session.scalar(select(Invite).where(Invite.token_hash == _hash(token)))
    return session.get(Person, invite.person_id) if invite else None


def admin_for_token(session: Session, token: str) -> str | None:
    """Who this administrator token belongs to: "Owner" for the main one, else a named administrator."""
    expected = os.environ.get("ORG_ATLAS_ADMIN_TOKEN", "")
    if not expected:
        raise HTTPException(503, "Administrator sign-in is not set up. Set ORG_ATLAS_ADMIN_TOKEN on the API.")
    if hmac.compare_digest(token.encode(), expected.encode()):
        return OWNER
    admin = session.scalar(select(Admin).where(Admin.token_hash == _hash(token), Admin.active.is_(True)))
    return admin.name if admin else None


def create_admin(session: Session, name: str) -> str:
    """Add a named administrator and return their token, which is shown once and stored only as a hash."""
    name = " ".join(name.split())
    if not 2 <= len(name) <= 80:
        raise ValueError("Give the administrator a name of 2 to 80 characters.")
    if name.lower() == OWNER.lower() or session.scalar(select(Admin).where(Admin.name == name)):
        raise ValueError(f"There is already an administrator called {name}.")
    token = secrets.token_urlsafe(32)
    session.add(Admin(name=name, token_hash=_hash(token)))
    session.commit()
    return token


def revoke_admin(session: Session, admin_id: int) -> str | None:
    admin = session.get(Admin, admin_id)
    if admin is None or not admin.active:
        return None
    admin.active = False
    session.execute(delete(SessionToken).where(SessionToken.is_admin.is_(True), SessionToken.actor == admin.name))
    session.commit()
    return admin.name


def start_session(session: Session, response: Response, person: Person | None = None, actor: str | None = None) -> None:
    token = secrets.token_urlsafe(32)
    life = PERSON_SESSION if person else ADMIN_SESSION
    session.add(SessionToken(
        token_hash=_hash(token),
        person_id=person.id if person else None,
        is_admin=person is None,
        actor=None if person else (actor or OWNER),
        expires_at=datetime.now(timezone.utc) + life,
    ))
    session.commit()
    response.set_cookie(
        COOKIE, token, max_age=int(life.total_seconds()), httponly=True, samesite="lax", path="/",
        secure=os.environ.get("ORG_ATLAS_COOKIE_SECURE") == "1",
    )


def end_session(session: Session, request: Request, response: Response) -> None:
    token = request.cookies.get(COOKIE)
    if token:
        session.execute(delete(SessionToken).where(SessionToken.token_hash == _hash(token)))
        session.commit()
    response.delete_cookie(COOKIE, path="/")


def current(request: Request, session: Session = Depends(get_session)) -> SessionToken | None:
    token = request.cookies.get(COOKIE)
    if not token:
        return None
    row = session.get(SessionToken, _hash(token))
    if row is None or row.expires_at <= datetime.now(timezone.utc):
        return None
    return row


def require_person(who: SessionToken | None = Depends(current), session: Session = Depends(get_session)) -> Person:
    if who is None:
        raise HTTPException(401, "Open your personal link to sign in.")
    if who.person_id is None:
        raise HTTPException(403, "Administrators cannot answer the feed. Open a person's link instead.")
    return session.get(Person, who.person_id)


def require_admin(who: SessionToken | None = Depends(current)) -> SessionToken:
    if who is None:
        raise HTTPException(401, "Sign in as an administrator.")
    if not who.is_admin:
        raise HTTPException(403, "Only an administrator can see this.")
    return who


def require_owner(who: SessionToken = Depends(require_admin)) -> SessionToken:
    if (who.actor or OWNER) != OWNER:
        raise HTTPException(403, "Only the owner, who signs in with the main administrator token, can do this.")
    return who
