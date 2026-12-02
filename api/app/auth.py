"""Who is asking.

Respondents sign in by opening a personal link. The link carries a random
token; only its hash is stored, so the database cannot be used to rebuild a
link. Administrators sign in with the token in ORG_ATLAS_ADMIN_TOKEN.
Either way the browser gets an HttpOnly cookie holding a session token,
again stored only as a hash.
"""
import hashlib
import hmac
import os
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import Depends, HTTPException, Request, Response
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from .db import get_session
from .models import Invite, Person, SessionToken

COOKIE = "org_atlas_session"
PERSON_SESSION = timedelta(days=30)
ADMIN_SESSION = timedelta(hours=12)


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


def admin_token_ok(token: str) -> bool:
    expected = os.environ.get("ORG_ATLAS_ADMIN_TOKEN", "")
    if not expected:
        raise HTTPException(503, "Administrator sign-in is not set up. Set ORG_ATLAS_ADMIN_TOKEN on the API.")
    return hmac.compare_digest(token.encode(), expected.encode())


def start_session(session: Session, response: Response, person: Person | None = None) -> None:
    token = secrets.token_urlsafe(32)
    life = PERSON_SESSION if person else ADMIN_SESSION
    session.add(SessionToken(
        token_hash=_hash(token),
        person_id=person.id if person else None,
        is_admin=person is None,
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
