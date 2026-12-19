"""Test setup. Environment is prepared BEFORE the app is imported, so tests never touch the real database,
recordings or e-mail settings in backend/.env."""
import os
import sys
import tempfile
from pathlib import Path

_TMP = tempfile.mkdtemp(prefix="boses_test_")
os.environ["BOSES_SECRET"] = "test-secret-" + "x" * 40
# Default: throwaway SQLite file. CI also runs the suite on Postgres by setting TEST_DATABASE_URL.
# Safety: that database gets DROPPED and rebuilt for every test, so only a local/CI server is accepted, never Supabase.
_PG = os.environ.get("TEST_DATABASE_URL", "")
if _PG:
    _host = _PG.split("@", 1)[-1].split("/", 1)[0].split(":", 1)[0]
    if _host not in ("localhost", "127.0.0.1", "postgres"):
        raise SystemExit(f"TEST_DATABASE_URL host '{_host}' is not local. Tests drop all tables, so refusing to run.")
os.environ["DATABASE_URL"] = _PG or f"sqlite:///{Path(_TMP, 'test.db').as_posix()}"
os.environ["BOSES_STORAGE"] = str(Path(_TMP, "storage"))
os.environ["BOSES_EMAIL_VERIFY"] = "off"
os.environ["BOSES_FAKE_AI"] = "1"
os.environ["BOSES_SPEAKER_URL"] = ""
os.environ["BOSES_STUDENT_SIGNUP"] = "open"
os.environ["BOSES_TEACHER_SIGNUP"] = "open"
os.environ["BOSES_MAX_UPLOAD_MB"] = "1"
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app import security  # noqa: E402
from app.db import Base, SessionLocal, engine  # noqa: E402
from sqlalchemy import event  # noqa: E402


@event.listens_for(engine, "connect")
def _sqlite_enforce_foreign_keys(dbapi_conn, _record):
    """SQLite ignores foreign keys unless asked. Postgres (Supabase) enforces them, so tests must too,
    otherwise a delete that works here would fail in production."""
    if engine.dialect.name == "sqlite":
        dbapi_conn.execute("PRAGMA foreign_keys=ON")

from app.main import app  # noqa: E402
from app.models import User  # noqa: E402


@pytest.fixture(autouse=True)
def clean_state():
    """Empty database and fresh rate-limit counters for every test."""
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    security._hits.clear()
    yield


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


def _signup(client, name, role, email=None, password="password123"):
    email = email or f"{name.lower()}@gmail.com"
    r = client.post("/api/register", json={"name": name, "email": email, "password": password, "role": role, "agree": True})
    assert r.status_code == 200, r.text
    return {"Authorization": "Bearer " + r.json()["token"]}, r.json()["user"]


@pytest.fixture
def teacher(client):
    return _signup(client, "Tess", "teacher")


@pytest.fixture
def teacher2(client):
    return _signup(client, "Tom", "teacher")


@pytest.fixture
def student(client):
    return _signup(client, "Sam", "student")


@pytest.fixture
def admin(client):
    h, u = _signup(client, "Ada", "student")
    with SessionLocal() as db:
        row = db.get(User, u["id"])
        row.role = "admin"
        db.commit()
        db.refresh(row)
        token = security.make_token(row)
    return {"Authorization": "Bearer " + token}, u


@pytest.fixture
def classroom(client, teacher):
    r = client.post("/api/classes", json={"name": "Science 7", "subject": "Science"}, headers=teacher[0])
    assert r.status_code == 200, r.text
    return r.json()
