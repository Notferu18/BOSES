"""The Alembic migrations must build the same schema as the models. If this fails you changed a model without
running:  alembic revision --autogenerate -m "what changed"   (then review the new file in migrations/versions).
Runs on SQLite by default, and on the CI Postgres when TEST_DATABASE_URL is set."""
import os
import subprocess
import sys
from pathlib import Path

import pytest
from sqlalchemy import text

from app.db import Base, engine

BACKEND = Path(__file__).resolve().parent.parent
PG = os.environ.get("TEST_DATABASE_URL", "")


def _alembic(db_url, *args):
    env = {**os.environ, "DATABASE_URL": db_url}
    return subprocess.run([sys.executable, "-m", "alembic", *args], cwd=BACKEND, env=env, capture_output=True, text=True)


@pytest.fixture
def db_url(tmp_path):
    if not PG:
        return f"sqlite:///{(tmp_path / 'm.db').as_posix()}"
    Base.metadata.drop_all(engine)                      # start empty: migrations must build everything themselves
    with engine.begin() as c:
        c.execute(text("DROP TABLE IF EXISTS alembic_version"))
    return PG


def test_migrations_match_models(db_url):
    up = _alembic(db_url, "upgrade", "head")
    assert up.returncode == 0, up.stderr
    chk = _alembic(db_url, "check")
    assert chk.returncode == 0, chk.stdout + chk.stderr


def test_downgrade_to_base(db_url):
    assert _alembic(db_url, "upgrade", "head").returncode == 0
    down = _alembic(db_url, "downgrade", "base")
    assert down.returncode == 0, down.stderr
