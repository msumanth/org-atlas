"""Time on every fact, and departments as nodes."""
from datetime import datetime, timedelta, timezone

from sqlalchemy import select, text

from app import assumptions as A
from app import cards, things
from app.db import engine
from app.graph import Graph
from app.migrate import migrate
from app.models import Edge, Node, Person
from app.settings import get_setting

SEND = "task:send-approved-po-list"
MATCH = "task:match-invoice-to-po"


def answer(session, pid, key, value):
    return cards.apply_answer(session, session.get(Person, pid), key, value)


def test_a_fact_carries_when_it_was_first_said(session):
    edge = session.scalar(select(Edge).where(Edge.type == "performs"))
    assert edge.created_at is not None and edge.updated_at is not None
    assert edge.confirmed_at is None  # a record, not something anyone has agreed to yet
    assert session.get(Node, MATCH).created_at is not None


def test_agreeing_sets_when_it_was_last_agreed(session):
    answer(session, "priya", f"handoff_next|{SEND}", MATCH)
    edge = session.scalar(select(Edge).where(Edge.type == "hands_off_to", Edge.src == SEND))
    assert edge.confirmed_at is None
    answer(session, "arjun", f"confirm_handoff|{edge.id}", True)
    session.refresh(edge)
    assert edge.confirmed_at is not None and edge.confirmed_at >= edge.created_at
    assert edge.updated_at >= edge.created_at


def test_rows_from_before_times_were_kept_stay_empty(session):
    session.commit()
    with engine.begin() as connection:
        for table, column in (("edges", "created_at"), ("edges", "updated_at"), ("edges", "confirmed_at"),
                              ("nodes", "created_at"), ("nodes", "updated_at")):
            connection.execute(text(f"ALTER TABLE {table} DROP COLUMN {column}"))
    migrate()
    migrate()  # safe to run again
    with engine.begin() as connection:
        assert connection.execute(text("SELECT count(*) FROM edges WHERE created_at IS NOT NULL")).scalar() == 0
        assert connection.execute(text("SELECT count(*) FROM nodes WHERE updated_at IS NOT NULL")).scalar() == 0


def test_the_import_makes_each_department_a_unit(session):
    g = Graph(session)
    units = {n.name for n in g.nodes.values() if n.type == "unit"}
    assert units == {"Procurement", "Finance", "Treasury"}
    part_of = {(g.nodes[e.src].name, g.nodes[e.dst].name) for e in g.edges_of("part_of")}
    assert len(part_of) == 5 and ("AP specialist", "Finance") in part_of
    assert g.nodes["role:ap-specialist"].props["department"] == "Finance"  # the text stays where it was


def test_the_import_stores_the_period_the_log_covers(session):
    records = get_setting(session, "records")
    assert records["log_from"] < records["log_to"]
    assert datetime.fromisoformat(records["imported_at"]).tzinfo is not None


def test_a_fact_goes_stale_after_the_assumed_days():
    a = A.merged(None)
    assert a["stale_after_days"] == 180
    now = datetime.now(timezone.utc)
    assert things.is_stale(now - timedelta(days=181), a) is True
    assert things.is_stale(now - timedelta(days=10), a) is False
    assert things.is_stale(None, a) is False  # no time kept: unknown, not stale
    assert A.validate({**A.DEFAULTS, "stale_after_days": 30})["stale_after_days"] == 30
