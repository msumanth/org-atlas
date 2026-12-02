"""Container start-up: wait for the database, create tables, load the sample if it is empty.

ORG_ATLAS_SAMPLE decides what an empty database gets:

    demo    sample records, and the feed answered for everyone except Daniel (default)
    fresh   sample records, no answers
    none    nothing

A database that already has data is never touched.

    python -m app.bootstrap
"""
import os
import sys
import time

from sqlalchemy import func, select
from sqlalchemy.exc import OperationalError

from .db import SessionLocal, engine
from .migrate import migrate
from .models import Node

WAIT_SECONDS = 60


def main() -> None:
    for _ in range(WAIT_SECONDS):
        try:
            with engine.connect():
                break
        except OperationalError:
            time.sleep(1)
    else:
        sys.exit(f"The database did not answer within {WAIT_SECONDS} seconds.")

    migrate()
    with SessionLocal() as session:
        empty = session.scalar(select(func.count()).select_from(Node)) == 0

    mode = os.environ.get("ORG_ATLAS_SAMPLE", "demo")
    if mode not in ("demo", "fresh", "none"):
        sys.exit(f"ORG_ATLAS_SAMPLE must be demo, fresh or none, not {mode!r}.")
    if not os.environ.get("ORG_ATLAS_ADMIN_TOKEN"):
        print("WARNING: ORG_ATLAS_ADMIN_TOKEN is not set, so nobody can sign in as an administrator.")
    elif len(os.environ["ORG_ATLAS_ADMIN_TOKEN"]) < 16 and os.environ["ORG_ATLAS_ADMIN_TOKEN"] != "local-admin":
        print("WARNING: ORG_ATLAS_ADMIN_TOKEN is short. Use something long and random; nothing limits sign-in attempts.")
    elif os.environ["ORG_ATLAS_ADMIN_TOKEN"] == "local-admin":
        print("WARNING: using the default administrator token 'local-admin'. Fine on your own machine, "
              "not anywhere other people can reach.")
    if not empty:
        from .settings import get_setting, set_setting

        with SessionLocal() as session:
            # Data loaded before process names existed can only be the sample.
            if get_setting(session, "process") is None:
                from .seed_import import SAMPLE_NOTICE, SAMPLE_PROCESS

                set_setting(session, "process", {"name": SAMPLE_PROCESS, "sample": True})
                if not get_setting(session, "notice"):
                    set_setting(session, "notice", SAMPLE_NOTICE)
                session.commit()
        print("Database already has data; leaving it as it is.")
        return
    if mode == "none":
        print("Database is empty and ORG_ATLAS_SAMPLE=none; loading nothing.")
        return

    from .seed_import import import_records

    with SessionLocal() as session:
        print("Loaded sample records:", import_records(session))
    if mode == "demo":
        from .demo_answers import run

        run(leave={"dan"})


if __name__ == "__main__":
    main()
