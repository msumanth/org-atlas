"""Bring an existing database up to the current tables.

New tables are created by SQLAlchemy. A column added to a table that already
exists needs a statement here. Every statement must be safe to run again.
"""
from sqlalchemy import text

from .db import Base, engine

STATEMENTS = [
    "ALTER TABLE sessions ADD COLUMN IF NOT EXISTS actor VARCHAR",
    # Time on every fact (0.8.0). No default: rows from before keep these empty.
    "ALTER TABLE nodes ADD COLUMN IF NOT EXISTS created_at TIMESTAMPTZ",
    "ALTER TABLE nodes ADD COLUMN IF NOT EXISTS updated_at TIMESTAMPTZ",
    "ALTER TABLE edges ADD COLUMN IF NOT EXISTS created_at TIMESTAMPTZ",
    "ALTER TABLE edges ADD COLUMN IF NOT EXISTS updated_at TIMESTAMPTZ",
    "ALTER TABLE edges ADD COLUMN IF NOT EXISTS confirmed_at TIMESTAMPTZ",
]


def migrate() -> None:
    Base.metadata.create_all(engine)
    with engine.begin() as connection:
        for statement in STATEMENTS:
            connection.execute(text(statement))
