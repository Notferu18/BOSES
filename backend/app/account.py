"""Email verification, forgot password, per-account notifications and settings, activity log."""
import hashlib
import hmac
import json
import secrets
import time
from collections import defaultdict
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import mailer
from .config import CODE_MINUTES, PASSWORD_MIN, SECRET_KEY, TEACHER_SIGNUP
from .db import get_db
from .models import (AuditLog, ClassSession, Classroom, ConsentForm, EmailCode, Enrollment, FlashcardProgress, Notification,
                     TeacherVoice, User, UserPref)
from .notify import admin_ids, audit, notify
from .security import check_password_policy, current_user, hash_password, make_token, rate_limited, require_role, verify_password
from .common import user_json

router = APIRouter(prefix="/api", tags=["account"])
MAX_TRIES, COOLDOWN = 5, 60


def _now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _hash(code: str, uid: int, purpose: str) -> str:
    return hmac.new(SECRET_KEY.encode(), f"{uid}:{purpose}:{code}".encode(), hashlib.sha256).hexdigest()


def pending_verify(db: Session, uid: int) -> bool:
    return db.scalar(select(EmailCode.id).where(EmailCode.user_id == uid, EmailCode.purpose == "verify")) is not None


def issue_code(db: Session, u: User, purpose: str, force: bool = False):
    """Create (or replace) a code and email it. Raises HTTPException 429 inside the cooldown, 502 if sending fails."""
    row = db.scalar(select(EmailCode).where(EmailCode.user_id == u.id, EmailCode.purpose == purpose))
    if row and not force and (_now() - row.sent_at).total_seconds() < COOLDOWN:
        raise HTTPException(429, f"Please wait {COOLDOWN - int((_now() - row.sent_at).total_seconds())} seconds before asking for another code")
    code = f"{secrets.randbelow(1_000_000):06d}"
    if row is None:
        row = EmailCode(user_id=u.id, purpose=purpose, code_hash="", expires_at=_now())
        db.add(row)
    row.code_hash, row.attempts = _hash(code, u.id, purpose), 0
    row.sent_at, row.expires_at = _now(), _now() + timedelta(minutes=CODE_MINUTES)
    db.flush()
    what = "confirm your email address" if purpose == "verify" else "reset your password"
    try:
        mailer.send(u.email, f"BOSES code: {code}",
                    f"Hello {u.name},\n\nYour BOSES code to {what} is:\n\n    {code}\n\nIt works for {CODE_MINUTES} minutes. "
                    "If you did not ask for it, ignore this email: nothing will change.\n\n- BOSES")
    except Exception as e:
        db.rollback()
        raise HTTPException(502, "The email could not be sent. Check the SMTP settings in the .env file. (" + str(e)[:80] + ")")


def check_code(db: Session, u: User, purpose: str, code: str) -> None:
    row = db.scalar(select(EmailCode).where(EmailCode.user_id == u.id, EmailCode.purpose == purpose))
    if row is None or row.expires_at < _now():
        raise HTTPException(400, "That code has expired. Ask for a new one.")
    if row.attempts >= MAX_TRIES:
        raise HTTPException(429, "Too many wrong codes. Ask for a new one.")
    # wrong guesses are also counted per account across resends, so a new code does not reset the limit
    if rate_limited("code-fail", (u.id, purpose), 15, 3600, count=False):
        raise HTTPException(429, "Too many wrong codes. Try again in an hour.")
    row.attempts += 1
    if not hmac.compare_digest(row.code_hash, _hash(code.strip(), u.id, purpose)):
        rate_limited("code-fail", (u.id, purpose), 15, 3600)
        db.commit()
        raise HTTPException(400, f"Wrong code. {MAX_TRIES - row.attempts} attempt(s) left.")
    db.delete(row)


def after_verified(db: Session, u: User):
    """Common finish after an email is confirmed: tell admins about a teacher waiting for approval, or log in."""
    if not u.is_active and u.role == "teacher" and TEACHER_SIGNUP == "approval":
        notify(db, admin_ids(db), "pending", f"{u.name} signed up as a teacher and is waiting for approval", "nav:users")
        db.commit()
        return {"pending": True, "message": "Email confirmed. An administrator must approve your teacher account before you can log in."}
    db.commit()
    return {"pending": False, "token": make_token(u), "user": user_json(u)}


class VerifyBody(BaseModel):
    email: str
    code: str


class EmailBody(BaseModel):
    email: str


class ResetBody(BaseModel):
    email: str
    code: str
    new: str


def _user(db, email):
    return db.scalar(select(User).where(User.email == email.strip().lower()))


@router.post("/verify-email")
def verify_email(b: VerifyBody, db: Session = Depends(get_db)):
    u = _user(db, b.email)
    if u is None or not pending_verify(db, u.id):
        raise HTTPException(400, "Nothing to confirm for this email. Try logging in.")
    check_code(db, u, "verify", b.code)
    audit(db, u, "email_verified", u.email)
    return after_verified(db, u)


@router.post("/resend-code")
def resend_code(b: EmailBody, db: Session = Depends(get_db)):
    u = _user(db, b.email)
    if u is not None and pending_verify(db, u.id):
        issue_code(db, u, "verify")
        db.commit()
    return {"sent": True}  # same answer whether or not the address exists


@router.post("/forgot")
def forgot(b: EmailBody, db: Session = Depends(get_db)):
    if mailer.mode() == "off":
        raise HTTPException(503, "Password reset by email is not set up. Ask the administrator to reset your password.")
    u = _user(db, b.email)
    if rate_limited("forgot", b.email.strip().lower(), 5, 3600):
        raise HTTPException(429, "Too many requests. Try again later.")
    if u is not None and u.is_active and not pending_verify(db, u.id):
        issue_code(db, u, "reset", force=True)
        db.commit()
    return {"sent": True}


@router.post("/reset")
def reset(b: ResetBody, db: Session = Depends(get_db)):
    check_password_policy(b.new)
    u = _user(db, b.email)
    if u is None:
        raise HTTPException(400, "Wrong code. Ask for a new one.")
    check_code(db, u, "reset", b.code)
    u.password_hash = hash_password(b.new)
    audit(db, u, "password_reset", "by email code")
    db.commit()
    return {"ok": True}


# ---------------- notifications (per account, stored on the server) ----------------
def note_json(n: Notification):
    return {"id": n.id, "kind": n.kind, "text": n.text, "link": n.link, "at": n.created_at.isoformat() + "Z", "read": n.read_at is not None}


@router.get("/notifications")
def notifications(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(Notification).where(Notification.user_id == user.id).order_by(Notification.id.desc()).limit(30)).all()
    unread = db.scalar(select(Notification.id).where(Notification.user_id == user.id, Notification.read_at.is_(None)).limit(1))
    return {"items": [note_json(n) for n in rows], "unread": sum(1 for n in rows if n.read_at is None), "any_unread": unread is not None}


class ReadBody(BaseModel):
    ids: list[int] | None = None


@router.post("/notifications/read")
def mark_read(b: ReadBody, user: User = Depends(current_user), db: Session = Depends(get_db)):
    q = select(Notification).where(Notification.user_id == user.id, Notification.read_at.is_(None))
    if b.ids:
        q = q.where(Notification.id.in_(b.ids))
    for n in db.scalars(q):
        n.read_at = _now()
    db.commit()
    return {"ok": True}


# ---------------- per-account settings ----------------
PREF_KEYS = {"done": bool, "fail": bool, "compact": bool, "lang": str}


@router.get("/me/prefs")
def get_prefs(user: User = Depends(current_user), db: Session = Depends(get_db)):
    row = db.scalar(select(UserPref).where(UserPref.user_id == user.id))
    return json.loads(row.data) if row else {}


@router.put("/me/prefs")
def put_prefs(body: dict, user: User = Depends(current_user), db: Session = Depends(get_db)):
    clean = {k: v for k, v in body.items() if k in PREF_KEYS and isinstance(v, PREF_KEYS[k]) and (k != "lang" or v in ("en", "fil"))}
    row = db.scalar(select(UserPref).where(UserPref.user_id == user.id))
    cur = json.loads(row.data) if row else {}
    cur.update(clean)
    if row is None:
        db.add(UserPref(user_id=user.id, data=json.dumps(cur)))
    else:
        row.data = json.dumps(cur)
    db.commit()
    return cur


# ---------------- delete my own account ----------------
class DeleteMe(BaseModel):
    password: str


@router.post("/me/delete")
def delete_my_account(body: DeleteMe, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Students and teachers can close their own account (password required).
    Student: everything is erased.  Teacher: the person is erased, but recordings and signed consent forms stay on
    file for the administrator (see the Data & Privacy notice), so the account is anonymised instead of removed."""
    if user.role == "admin":
        raise HTTPException(400, "Administrator accounts cannot be deleted here. Ask another administrator to do it.")
    if not verify_password(body.password, user.password_hash):
        raise HTTPException(403, "That password is not correct")
    uid, role = user.id, user.role
    if db.scalar(select(ClassSession.id).where(ClassSession.teacher_id == uid, ClassSession.status == "processing")):
        raise HTTPException(409, "A recording is still processing. Try again when it finishes.")
    for model, col in ((Enrollment, Enrollment.student_id), (FlashcardProgress, FlashcardProgress.student_id),
                       (Notification, Notification.user_id), (UserPref, UserPref.user_id), (EmailCode, EmailCode.user_id),
                       (TeacherVoice, TeacherVoice.user_id)):
        for row in db.scalars(select(model).where(col == uid)):
            db.delete(row)
    db.flush()  # rows that point at this user must go first, or the database refuses to delete the user
    keep_records = role == "teacher" and (db.scalar(select(ClassSession.id).where(ClassSession.teacher_id == uid))
                                          or db.scalar(select(ConsentForm.id).where(ConsentForm.uploader_id == uid)))
    if keep_records:
        user.name, user.email = "Deleted teacher", f"deleted-{uid}@deleted.invalid"
        user.password_hash, user.is_active = hash_password(secrets.token_urlsafe(32)), False
        how = "anonymised, recordings kept for the administrator"
    else:
        for c in db.scalars(select(Classroom).where(Classroom.teacher_id == uid)):
            for e in db.scalars(select(Enrollment).where(Enrollment.classroom_id == c.id)):
                db.delete(e)
            db.delete(c)
        db.flush()
        db.delete(user)
        how = "deleted"
    audit(db, None, "account_deleted", f"{role} account #{uid} {how} by its owner")   # no name or email is logged
    db.commit()
    return {"deleted": True, "kept_records": bool(keep_records)}


# ---------------- activity log (admin) ----------------
@router.get("/admin/audit")
def audit_log(limit: int = 200, action: str | None = None, user: User = Depends(require_role("admin")), db: Session = Depends(get_db)):
    q = select(AuditLog).order_by(AuditLog.id.desc()).limit(min(limit, 500))
    if action:
        q = q.where(AuditLog.action == action)
    rows = db.scalars(q).all()
    actions = [a for (a,) in db.execute(select(AuditLog.action).distinct())]
    return {"actions": sorted(actions), "items": [{"id": r.id, "who": r.user_name, "action": r.action, "detail": r.detail,
                                                      "at": r.created_at.isoformat() + "Z"} for r in rows]}
