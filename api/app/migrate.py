"""Bring an existing database up to the current tables.

New tables are created by SQLAlchemy. A column added to a table that already
exists needs a statement here. Every statement must be safe to run again.
"""
from sqlalchemy import text

from .db import Base, engine

STATEMENTS = [
    "ALTER TABLE sessions ADD COLUMN IF NOT EXISTS actor VARCHAR",
]


def migrate() -> None:
    Base.metadata.create_all(engine)
    with engine.begin() as connection:
        for statement in STATEMENTS:
            connection.execute(text(statement))
