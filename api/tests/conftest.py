import os

import pytest

# Tests wipe the database they are pointed at, so refuse anything not named for testing.
url = os.environ.get("DATABASE_URL", "")
if "test" not in url.rsplit("/", 1)[-1]:
    raise RuntimeError(
        "Set DATABASE_URL to a throwaway database whose name contains 'test', e.g. "
        "postgresql+psycopg://orgatlas:orgatlas@localhost:5432/orgatlas_test"
    )

from app import auth  # noqa: E402
from app.db import SessionLocal  # noqa: E402
from app.seed_import import import_records, reset_schema  # noqa: E402


@pytest.fixture()
def session():
    reset_schema()
    auth.FAILED.clear()
    with SessionLocal() as s:
        import_records(s)
        yield s
