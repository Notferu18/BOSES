"""Admin-only endpoints: overview, users, all sessions."""
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import consent
from .common import session_json, user_json
from .config import PASSWORD_MIN
from .db import get_db
from .models import ClassSession, Classroom, Enrollment, TeacherVoice, User
from .security import hash_password, require_role, verify_password

router = APIRouter(prefix="/api/admin", tags=["admin"], dependencies=[Depends(require_role("admin"))])
ROLES = {"teacher", "student", "admin"}


def need_admin_password(me: User, given: str | None):
    """Creating or promoting an administrator needs the acting admin's own password again."""
    if not given or not verify_password(given, me.password_hash):
        raise HTTPException(403, "Your administrator password is required and it did not match")


class NewUser(BaseModel):
    confirm_password: str | None = None
    name: str
    email: str
    password: str
    role: str


class EditUser(BaseModel):
    confirm_password: str | None = None
    name: str | None = None
    role: str | None = None
    is_active: bool | None = None
    password: str | None = None


@router.get("/stats")
def stats(db: Session = Depends(get_db)):
    users = dict(db.execute(select(User.role, func.count()).group_by(User.role)).all())
    status = dict(db.execute(select(ClassSession.status, func.count()).group_by(ClassSession.status)).all())
    raw_bytes = 0
    for (p,) in db.execute(select(ClassSession.raw_path)):
        if p and Path(p).exists():
            raw_bytes += Path(p).stat().st_size
    return {"users": users, "classes": db.scalar(select(func.count()).select_from(Classroom)) or 0,
            "enrollments": db.scalar(select(func.count()).select_from(Enrollment)) or 0,
            "sessions": status,
            "hidden_sessions": db.scalar(select(func.count()).select_from(ClassSession)
                                         .where(ClassSession.hidden_by_teacher.is_(True))) or 0,
            "raw_audio_bytes": raw_bytes,
            "consent_forms": consent.counts(db),
            "inactive_teachers": db.scalar(select(func.count()).select_from(User)
                                           .where(User.role == "teacher", User.is_active.is_(False))) or 0}


@router.get("/users")
def users(db: Session = Depends(get_db)):
    taught = dict(db.execute(select(ClassSession.teacher_id, func.count()).group_by(ClassSession.teacher_id)).all())
    joined = dict(db.execute(select(Enrollment.student_id, func.count()).group_by(Enrollment.student_id)).all())
    voiced = {i for (i,) in db.execute(select(TeacherVoice.user_id))}
    return [{**user_json(u), "sessions": taught.get(u.id, 0), "classes": joined.get(u.id, 0),
             "voice_enrolled": u.id in voiced} for u in db.scalars(select(User).order_by(User.role, User.name))]


@router.post("/users")
def create_user(body: NewUser, me: User = Depends(require_role("admin")), db: Session = Depends(get_db)):
    if body.role == "admin":
        need_admin_password(me, body.confirm_password)
    email = body.email.strip().lower()
    if body.role not in ROLES:
        raise HTTPException(400, "Role must be teacher, student or admin")
    if "@" not in email or len(body.password) < PASSWORD_MIN or not body.name.strip():
        raise HTTPException(400, "Name, a valid email and a password of 6+ characters are required")
    if db.scalar(select(User.id).where(User.email == email)):
        raise HTTPException(409, "That email is already used")
    u = User(name=body.name.strip()[:120], email=email, role=body.role, password_hash=hash_password(body.password))
    db.add(u)
    db.commit()
    return user_json(u)


@router.patch("/users/{uid}")
def edit_user(uid: int, body: EditUser, me: User = Depends(require_role("admin")), db: Session = Depends(get_db)):
    u = db.get(User, uid)
    if u is None:
        raise HTTPException(404, "User not found")
    if body.role == "admin" and u.role != "admin" or body.password and u.role == "admin" and u.id != me.id:
        need_admin_password(me, body.confirm_password)  # promoting to admin, or resetting another admin's password
    if u.id == me.id and (body.is_active is False or (body.role and body.role != "admin")):
        raise HTTPException(400, "You cannot disable or demote your own account")
    if body.name and body.name.strip():
        u.name = body.name.strip()[:120]
    if body.role:
        if body.role not in ROLES:
            raise HTTPException(400, "Bad role")
        u.role = body.role
    if body.is_active is not None:
        u.is_active = body.is_active
    if body.password:
        if len(body.password) < PASSWORD_MIN:
            raise HTTPException(400, "Password must be 6+ characters")
        u.password_hash = hash_password(body.password)
    db.commit()
    return user_json(u)


@router.delete("/users/{uid}")
def delete_user(uid: int, me: User = Depends(require_role("admin")), db: Session = Depends(get_db)):
    u = db.get(User, uid)
    if u is None:
        raise HTTPException(404, "User not found")
    if u.id == me.id:
        raise HTTPException(400, "You cannot delete your own account")
    if db.scalar(select(Classroom.id).where(Classroom.teacher_id == u.id)) or \
            db.scalar(select(ClassSession.id).where(ClassSession.teacher_id == u.id)):
        raise HTTPException(409, "This teacher owns classes or recordings. Disable the account instead.")
    for e in db.scalars(select(Enrollment).where(Enrollment.student_id == u.id)):
        db.delete(e)
    db.delete(u)
    db.commit()
    return {"deleted": uid}


@router.get("/sessions")
def all_sessions(db: Session = Depends(get_db), me: User = Depends(require_role("admin"))):
    q = select(ClassSession).order_by(ClassSession.created_at.desc())
    return [session_json(db, s, me) for s in db.scalars(q)]
