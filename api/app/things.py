"""Things a task needs or produces (Artifact nodes), and how fresh a fact is."""
from datetime import datetime, timedelta, timezone


def is_stale(when: datetime | None, a: dict) -> bool:
    """True when a fact was last said or agreed longer ago than the assumed number of days.

    A fact with no time (written before times were kept) is unknown, not stale."""
    if when is None:
        return False
    return datetime.now(timezone.utc) - when > timedelta(days=a["stale_after_days"])
