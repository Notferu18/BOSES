"""Deleting accounts must not trip foreign keys. This broke on Postgres before (SQLite let it slide), so these tests
run with foreign keys enforced on both databases."""
import io
from datetime import timedelta

import pytest
from sqlalchemy import select

from app.db import SessionLocal
from app.models import (ClassSession, Classroom, ConsentForm, EmailCode, Enrollment, Flashcard, FlashcardProgress,
                        Notification, TeacherVoice, User, UserPref, now)

PW = "password123"


def _exists(model, **kw):
    with SessionLocal() as db:
        return db.scalar(select(model).filter_by(**kw)) is not None


def _fill_student_rows(student_id, teacher_id, classroom_id):
    """Everything that can point at a student: enrollment, flashcard progress, notification, prefs, e-mail code."""
    with SessionLocal() as db:
        s = ClassSession(classroom_id=classroom_id, teacher_id=teacher_id, title="L1", status="completed")
        db.add(s)
        db.flush()
        card = Flashcard(session_id=s.id, question="Q", answer="A")
        db.add(card)
        db.flush()
        db.add_all([FlashcardProgress(student_id=student_id, card_id=card.id),
                    Notification(user_id=student_id, kind="ready", text="ready"),
                    UserPref(user_id=student_id, data="{}"),
                    EmailCode(user_id=student_id, purpose="reset", code_hash="x", expires_at=now() + timedelta(hours=1))])
        db.commit()


@pytest.fixture
def enrolled(client, teacher, student, classroom):
    client.post("/api/classes/join", json={"code": classroom["code"]}, headers=student[0])
    _fill_student_rows(student[1]["id"], teacher[1]["id"], classroom["id"])
    return student


def test_student_deletes_own_account(client, enrolled):
    uid = enrolled[1]["id"]
    assert client.post("/api/me/delete", json={"password": "wrong"}, headers=enrolled[0]).status_code == 403
    assert _exists(User, id=uid)
    r = client.post("/api/me/delete", json={"password": PW}, headers=enrolled[0])
    assert r.status_code == 200 and r.json()["deleted"] is True
    assert not _exists(User, id=uid)
    for model, col in ((Enrollment, "student_id"), (FlashcardProgress, "student_id"), (Notification, "user_id"),
                       (UserPref, "user_id"), (EmailCode, "user_id")):
        assert not _exists(model, **{col: uid}), model.__name__


def test_admin_deletes_student(client, admin, enrolled, classroom):
    uid = enrolled[1]["id"]
    assert client.delete(f"/api/admin/users/{uid}", headers=admin[0]).status_code == 200
    assert not _exists(User, id=uid)
    assert _exists(Classroom, id=classroom["id"])          # the teacher's class stays
    assert client.get("/api/me", headers=enrolled[0]).status_code == 401


def test_teacher_with_empty_class_is_fully_deleted(client, teacher, student, classroom):
    client.post("/api/classes/join", json={"code": classroom["code"]}, headers=student[0])
    with SessionLocal() as db:
        db.add(TeacherVoice(user_id=teacher[1]["id"], embedding="[0.1]"))
        db.commit()
    r = client.post("/api/me/delete", json={"password": PW}, headers=teacher[0])
    assert r.status_code == 200 and r.json()["kept_records"] is False
    assert not _exists(User, id=teacher[1]["id"])
    assert not _exists(Classroom, id=classroom["id"])
    assert not _exists(Enrollment, classroom_id=classroom["id"])
    assert not _exists(TeacherVoice, user_id=teacher[1]["id"])
    assert _exists(User, id=student[1]["id"])               # the student account is untouched


def _record(client, teacher, classroom):
    r = client.post("/api/sessions", data={"classroom_id": classroom["id"], "title": "Lesson"},
                    files={"file": ("a.wav", io.BytesIO(b"RIFFfake"), "audio/wav")}, headers=teacher[0])
    assert r.status_code == 200, r.text


def test_teacher_with_recordings_is_anonymised_not_deleted(client, teacher, classroom):
    _record(client, teacher, classroom)
    r = client.post("/api/me/delete", json={"password": PW}, headers=teacher[0])
    assert r.status_code == 200 and r.json()["kept_records"] is True
    with SessionLocal() as db:
        u = db.get(User, teacher[1]["id"])
        assert u is not None and u.is_active is False
        assert u.name == "Deleted teacher" and "tess" not in u.email
        assert db.scalar(select(ClassSession).where(ClassSession.teacher_id == u.id)) is not None   # recording kept
    assert client.post("/api/login", json={"email": "tess@gmail.com", "password": PW}).status_code == 401


def test_admin_cannot_delete_teacher_with_recordings(client, admin, teacher, classroom):
    _record(client, teacher, classroom)
    assert client.delete(f"/api/admin/users/{teacher[1]['id']}", headers=admin[0]).status_code == 409
    assert _exists(User, id=teacher[1]["id"])


def test_admin_cannot_delete_teacher_with_consent_forms(client, admin, teacher):
    with SessionLocal() as db:
        db.add(ConsentForm(kind="teacher", uploader_id=teacher[1]["id"], file_name="c.pdf", stored_path="x"))
        db.commit()
    assert client.delete(f"/api/admin/users/{teacher[1]['id']}", headers=admin[0]).status_code == 409


def test_admin_deletes_teacher_with_empty_class(client, admin, teacher, student, classroom):
    client.post("/api/classes/join", json={"code": classroom["code"]}, headers=student[0])
    assert client.delete(f"/api/admin/users/{teacher[1]['id']}", headers=admin[0]).status_code == 200
    assert not _exists(Classroom, id=classroom["id"])
    assert not _exists(Enrollment, classroom_id=classroom["id"])


def test_admins_are_protected(client, admin):
    assert client.delete(f"/api/admin/users/{admin[1]['id']}", headers=admin[0]).status_code == 400
    assert client.post("/api/me/delete", json={"password": PW}, headers=admin[0]).status_code == 400
