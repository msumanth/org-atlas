"""Small key/value store for what an administrator sets."""
import hashlib

from sqlalchemy.orm import Session

from .models import Setting

NOTICE_PLACEHOLDER = (
    "This is where your organization explains what this tool is for and how your answers will be used. "
    "An administrator needs to write this before links are sent out."
)
DEFAULT_PROCESS = {"name": "Unnamed process", "sample": False}


def get_setting(session: Session, key: str, default=None):
    row = session.get(Setting, key)
    return default if row is None else row.value.get("v", default)


def set_setting(session: Session, key: str, value) -> None:
    row = session.get(Setting, key)
    if row is None:
        session.add(Setting(key=key, value={"v": value}))
    else:
        row.value = {"v": value}


def notice_text(session: Session) -> str:
    return get_setting(session, "notice") or NOTICE_PLACEHOLDER


def notice_hash(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def process_info(session: Session) -> dict:
    return {**DEFAULT_PROCESS, **(get_setting(session, "process") or {})}
