import re
import time
import uuid
from collections import defaultdict
from pathlib import Path

from fastapi import BackgroundTasks, Depends, Request, FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

import json
import tempfile

from . import account, admin, autofix, classes, consent, explain, flashcards, language, mailer, pipeline, review, speakers, spelling, training
from .notify import admin_ids, audit, notify
from .common import (fix_json, class_json, delete_session_files, get_session_or_404, is_enrolled, session_json,
                     user_json)
from .config import (AUTO_CREATE_TABLES, EMAIL_DOMAINS, ALLOWED_EXT, FRONTEND_DIR, FAKE_AI, MAX_UPLOAD_MB, PASSWORD_MIN, RAW_DIR, STUDENT_SIGNUP,
                     STUDENT_TRANSCRIPT, TEACHER_SIGNUP)
from .db import Base, SessionLocal, engine, get_db
from .models import now as utcnow, ClassSession, Classroom, Enrollment, SessionReview, TeacherVoice, TranscriptSegment, User, WordFix
from .security import (burn_password_check, check_password_policy, current_user, hash_password, make_token, needs_rehash,
                       rate_limited, require_role, verify_password)

if AUTO_CREATE_TABLES:
    Base.metadata.create_all(engine)
app = FastAPI(title="BOSES", docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:8001", "http://127.0.0.1:8001"],
                   allow_methods=["*"], allow_headers=["*"])
@app.middleware("http")
async def security_headers(request: Request, call_next):
    resp = await call_next(request)
    resp.headers.setdefault("X-Content-Type-Options", "nosniff")
    resp.headers.setdefault("X-Frame-Options", "DENY")
    resp.headers.setdefault("Referrer-Policy", "no-referrer")
    resp.headers.setdefault("Content-Security-Policy", "frame-ancestors 'none'; base-uri 'self'; form-action 'self'")
    if request.url.path.startswith("/api/"):
        resp.headers.setdefault("Cache-Control", "no-store")
    return resp


app.include_router(classes.router)
app.include_router(admin.router)
app.include_router(account.router)
app.include_router(consent.router)
app.include_router(flashcards.router)
app.include_router(language.router)
app.include_router(training.router)
app.include_router(review.router)


class Register(BaseModel):
    name: str
    email: str
    password: str
    role: str  # student | teacher
    agree: bool = False


EMAIL_RE = re.compile(r"^[a-z0-9][a-z0-9._%+\-]{0,63}@[a-z0-9.\-]+\.[a-z]{2,}$")


@app.get("/api/signup-options")
def signup_options():
    """Tells the login page which sign-up choices to show."""
    return {"student": STUDENT_SIGNUP != "off", "teacher": TEACHER_SIGNUP != "off",
            "teacher_needs_approval": TEACHER_SIGNUP == "approval", "password_min": PASSWORD_MIN,
            "verify_email": mailer.mode() != "off", "reset_by_email": mailer.mode() != "off"}


@app.post("/api/register")
def register(body: Register, request: Request, db: Session = Depends(get_db)):
    role = body.role.strip().lower()
    mode = {"student": STUDENT_SIGNUP, "teacher": TEACHER_SIGNUP}.get(role)
    if mode is None:
        raise HTTPException(400, "Choose Student or Teacher")
    if mode == "off":
        raise HTTPException(403, f"{role.capitalize()} sign-up is turned off. Ask the administrator for an account.")
    ip = request.client.host if request.client else "?"
    now = time.time()
    if rate_limited("signup", ip, 10, 3600, count=False):
        raise HTTPException(429, "Too many sign-ups from this device. Try again later.")
    name, email = body.name.strip(), body.email.strip().lower()
    if not name or not EMAIL_RE.match(email) or ".." in email:
        raise HTTPException(400, "Enter your name and a valid email address")
    if email.rsplit("@", 1)[1] not in EMAIL_DOMAINS:
        raise HTTPException(400, "Use an email from a real provider such as Gmail, Yahoo, Outlook, iCloud, Proton, Zoho, AOL, Tuta, GMX, Mail.com or Yandex")
    check_password_policy(body.password)
    if not body.agree:
        raise HTTPException(400, "Please agree to the data privacy notice to continue")
    if db.scalar(select(User.id).where(User.email == email)):
        raise HTTPException(409, "That email already has an account. Log in instead.")
    pending = role == "teacher" and mode == "approval"
    u = User(name=name, email=email, password_hash=hash_password(body.password), role=role, is_active=not pending)
    db.add(u)
    db.flush()
    if mailer.mode() != "off":  # confirm the mailbox first; the account stays locked until the code is entered
        try:
            account.issue_code(db, u, "verify", force=True)
        except HTTPException:
            db.rollback()
            raise
        audit(db, u, "signup", f"{role} {email} (waiting for email confirmation)")
        db.commit()
        rate_limited("signup", ip, 10, 3600)
        return {"verify": True, "email": email}
    audit(db, u, "signup", f"{role} {email}")
    if pending:
        notify(db, admin_ids(db), "pending", f"{u.name} signed up as a teacher and is waiting for approval", "nav:users")
    db.commit()
    rate_limited("signup", ip, 10, 3600)
    if pending:
        return {"pending": True, "message": "Account created. An administrator must approve your teacher account before you can log in."}
    return {"pending": False, "token": make_token(u), "user": user_json(u)}


class Login(BaseModel):
    email: str
    password: str


@app.get("/api/health")
def health():
    return {"status": "ok", "fake_ai": FAKE_AI}


@app.post("/api/login")
def login(body: Login, request: Request, db: Session = Depends(get_db)):
    email = body.email.strip().lower()
    ip = request.client.host if request.client else "?"
    if rate_limited("login", (ip, email), 6, 600, count=False) or rate_limited("login-ip", ip, 60, 600, count=False):
        raise HTTPException(429, "Too many wrong attempts. Wait a few minutes and try again.")
    u = db.scalar(select(User).where(User.email == email))
    if u is None:
        burn_password_check(body.password)
    if u is None or not verify_password(body.password, u.password_hash):
        rate_limited("login", (ip, email), 6, 600)
        rate_limited("login-ip", ip, 60, 600)
        raise HTTPException(401, "Wrong email or password")
    if account.pending_verify(db, u.id):
        raise HTTPException(403, "Verify your email first: enter the code we sent you.")
    if not u.is_active:
        raise HTTPException(403, "This account is not active. Teacher accounts need administrator approval; otherwise contact the administrator.")
    if needs_rehash(u.password_hash):       # upgrade old hashes to the current iteration count
        u.password_hash = hash_password(body.password)
    audit(db, u, "login", u.role)
    db.commit()
    return {"token": make_token(u), "user": user_json(u)}


@app.get("/api/me")
def me(user: User = Depends(current_user)):
    return user_json(user)


class EditMe(BaseModel):
    name: str


class NewPassword(BaseModel):
    current: str
    new: str


@app.get("/api/config")
def config_for_ui(user: User = Depends(current_user)):
    return {"student_transcript": STUDENT_TRANSCRIPT, "password_min": PASSWORD_MIN}


@app.patch("/api/me")
def edit_me(body: EditMe, user: User = Depends(current_user), db: Session = Depends(get_db)):
    name = body.name.strip()
    if not name:
        raise HTTPException(400, "Name cannot be empty")
    user.name = name[:120]
    db.commit()
    return user_json(user)


@app.post("/api/me/password")
def change_password(body: NewPassword, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if not verify_password(body.current, user.password_hash):
        raise HTTPException(400, "Current password is wrong")
    check_password_policy(body.new, "New password")
    user.password_hash = hash_password(body.new)
    db.commit()
    return {"changed": True, "token": make_token(user)}      # older tokens stop working; this one replaces the caller's


@app.get("/api/me/voice")
def voice_status(user: User = Depends(require_role("teacher")), db: Session = Depends(get_db)):
    v = db.scalar(select(TeacherVoice).where(TeacherVoice.user_id == user.id))
    return {"service_on": speakers.enabled(), "enrolled": v is not None,
            "voiced_seconds": v.voiced_seconds if v else 0, "created_at": v.created_at.isoformat() + "Z" if v else None}


@app.post("/api/me/voice")
def voice_enrol(file: UploadFile = File(...), start: float = Form(0), seconds: float = Form(0), consent: bool = Form(False),
                user: User = Depends(require_role("teacher")), db: Session = Depends(get_db)):
    """Teacher records a short sample, or uploads an audio file of the teacher's voice (optionally only seconds of it from start).
    Only the numeric voice profile is kept; the audio is deleted."""
    if not speakers.enabled():
        raise HTTPException(503, "Speaker labeling is not turned on yet (BOSES_SPEAKER_URL is empty).")
    if seconds and seconds > 0 and not consent:
        raise HTTPException(400, "Tick the box to confirm the person whose voice this is agreed to it.")
    ext = Path(file.filename or "").suffix.lower() or ".webm"
    if ext not in ALLOWED_EXT:
        raise HTTPException(400, "Unsupported audio type")
    tmp = Path(tempfile.mkdtemp())
    try:
        src, dst = tmp / ("in" + ext), tmp / "voice.wav"
        data = file.file.read(200 * 1024 * 1024 + 1)
        if len(data) > 200 * 1024 * 1024:
            raise HTTPException(413, "File too large (200 MB max). Upload a shorter clip of the teacher speaking.")
        src.write_bytes(data)
        try:
            if seconds and seconds > 0:       # use only a stretch of a longer recording
                import subprocess
                r = subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-protocol_whitelist", "file,pipe", "-ss", str(max(0.0, start)), "-t", str(min(float(seconds), 120.0)),
                                    "-i", str(src), "-vn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", str(dst)], capture_output=True, text=True)
                if r.returncode != 0 or not dst.exists():
                    raise RuntimeError("Could not read that part of the audio file.")
            else:
                pipeline.convert_to_wav(str(src), str(dst))
            emb, secs = speakers.enrol(str(dst))
        except (speakers.SpeakerError, RuntimeError) as e:
            raise HTTPException(503, str(e))
    finally:
        for f in tmp.glob("*"):
            f.unlink(missing_ok=True)
        tmp.rmdir()
    if secs < 8:
        raise HTTPException(422, "Sample too short or too quiet. Use at least 15 seconds of clear speech.")
    if seconds and seconds > 0:
        audit(db, user, "voice_profile_from_upload", "consent confirmed" if consent else "consent NOT confirmed")
    v = db.scalar(select(TeacherVoice).where(TeacherVoice.user_id == user.id))
    if v is None:
        v = TeacherVoice(user_id=user.id, embedding="[]")
        db.add(v)
    v.embedding, v.voiced_seconds = json.dumps(emb), secs
    db.commit()
    return {"enrolled": True, "voiced_seconds": secs}


@app.delete("/api/me/voice")
def voice_delete(user: User = Depends(require_role("teacher")), db: Session = Depends(get_db)):
    v = db.scalar(select(TeacherVoice).where(TeacherVoice.user_id == user.id))
    if v:
        db.delete(v)
        db.commit()
    return {"enrolled": False}


@app.get("/api/sessions")
def list_sessions(classroom_id: int | None = None, user: User = Depends(current_user),
                  db: Session = Depends(get_db)):
    q = select(ClassSession).order_by(ClassSession.created_at.desc())
    if classroom_id is not None:
        q = q.where(ClassSession.classroom_id == classroom_id)
    if user.role == "teacher":
        q = q.where(ClassSession.teacher_id == user.id, ClassSession.hidden_by_teacher.is_(False))
    elif user.role == "student":
        q = (q.join(Enrollment, Enrollment.classroom_id == ClassSession.classroom_id)
              .where(Enrollment.student_id == user.id, ClassSession.status == "completed",
                     ClassSession.hidden_by_teacher.is_(False)))
    return [session_json(db, s, user) for s in db.scalars(q)]


@app.post("/api/sessions")
async def save_recording(classroom_id: int = Form(...), title: str = Form(...),
                         file: UploadFile = File(...),
                         user: User = Depends(require_role("teacher", "admin")),
                         db: Session = Depends(get_db)):
    c = db.get(Classroom, classroom_id)
    if c is None or (user.role == "teacher" and c.teacher_id != user.id):
        raise HTTPException(404, "Class not found")
    ext = Path(file.filename or "").suffix.lower() or ".webm"
    if ext not in ALLOWED_EXT:
        raise HTTPException(400, f"Unsupported audio type {ext}")
    s = ClassSession(classroom_id=c.id, teacher_id=c.teacher_id,
                     title=title.strip()[:200] or "Untitled session", status="recorded")
    db.add(s)
    db.flush()
    dest = RAW_DIR / f"{s.id}_{uuid.uuid4().hex[:8]}{ext}"
    size, limit = 0, MAX_UPLOAD_MB * 1024 * 1024
    with open(dest, "wb") as f:
        while chunk := await file.read(1024 * 1024):
            size += len(chunk)
            if size > limit:
                f.close()
                dest.unlink(missing_ok=True)
                db.rollback()
                raise HTTPException(413, f"File is larger than {MAX_UPLOAD_MB} MB")
            f.write(chunk)
    if size == 0:
        dest.unlink(missing_ok=True)
        db.rollback()
        raise HTTPException(400, "The recording is empty")
    s.raw_path = str(dest)
    db.commit()
    return session_json(db, s, user)


@app.post("/api/sessions/{sid}/process")
def process(sid: int, bg: BackgroundTasks, clean: str | None = None, redo: bool = False, user: User = Depends(require_role("teacher", "admin")),
            db: Session = Depends(get_db)):
    s = get_session_or_404(db, sid, user)
    if s.status == "processing":
        raise HTTPException(409, "Already processing")
    if s.status == "completed" and not redo:
        raise HTTPException(409, "Already processed")
    s.status, s.error = "processing", None
    audit(db, user, "session_reprocessed" if redo else "session_processed", s.title)
    db.commit()
    bg.add_task(pipeline.run, s.id, clean)
    return session_json(db, s, user)


@app.post("/api/sessions/{sid}/notes")
def rewrite_notes(sid: int, bg: BackgroundTasks, part: str = "all", user: User = Depends(require_role("teacher", "admin")), db: Session = Depends(get_db)):
    """Rewrite overview, keywords and flashcards from the current transcript. Fast: no audio is processed."""
    s = get_session_or_404(db, sid, user)
    if s.status != "completed":
        raise HTTPException(409, "Process the recording first")
    if part not in ("all", "summary", "cards"):
        raise HTTPException(400, "part must be summary, cards or all")
    s.status, s.error = "processing", None
    audit(db, user, "notes_rewritten", s.title + " (" + part + ")")
    db.commit()
    bg.add_task(pipeline.regen_notes, s.id, part)
    return session_json(db, s, user)


def _unstick(s):
    """A session marked 'processing' that no worker is running (server restarted, window closed). Put it back."""
    s.status = "completed" if s.segments else "failed"
    s.error = None if s.segments else "Processing was interrupted. Press Retry processing."


@app.on_event("startup")
def _recover_interrupted():
    with SessionLocal() as db:
        for s in db.scalars(select(ClassSession).where(ClassSession.status == "processing")).all():
            _unstick(s)
        db.commit()


@app.post("/api/sessions/{sid}/cancel")
def cancel_processing(sid: int, user: User = Depends(require_role("teacher", "admin")), db: Session = Depends(get_db)):
    """Stop a recording that is processing. It stops at the next step; a stuck one is reset at once."""
    s = get_session_or_404(db, sid, user)
    if s.status != "processing":
        raise HTTPException(409, "Not processing")
    audit(db, user, "session_cancelled", s.title)
    if s.id in pipeline.RUNNING:
        pipeline.CANCELLED.add(s.id)
    else:
        _unstick(s)
    db.commit()
    return session_json(db, s, user)


@app.get("/api/sessions/{sid}")
def get_session(sid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return session_json(db, get_session_or_404(db, sid, user), user, detail=True)


@app.get("/api/sessions/{sid}/explain")
def explain_notes(sid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """SHAP importance and the reason for each key sentence, plus a popup (definition, timestamps) for each key term."""
    s = get_session_or_404(db, sid, user)
    fixes = list(db.scalars(select(WordFix).where(WordFix.session_id == sid)))
    ks = [x for x in s.summaries if x.summary_type == "extractive"]
    lines = [x for x in (ks[0].content.split("\n") if ks else []) if x.strip()]
    d = explain.build(s.segments, fixes, sorted(s.keywords, key=lambda k: k.score), lines)
    if user.role == "student" and not STUDENT_TRANSCRIPT:
        for t in d["terms"].values():
            t["secs"] = []
        for x in d["sentences"]:
            x["at"] = None
    return d


@app.post("/api/sessions/{sid}/spellcheck")
def spellcheck(sid: int, user: User = Depends(require_role("teacher", "admin")), db: Session = Depends(get_db)):
    """Fix Bisaya spelling automatically. Every fix can be undone from the session page."""
    s = get_session_or_404(db, sid, user)
    if s.status != "completed":
        raise HTTPException(409, "Process the recording first")
    autofix.run(db, sid, [x.text for x in s.segments])
    db.commit()
    fixes = db.scalars(select(WordFix).where(WordFix.session_id == sid).order_by(WordFix.id)).all()
    return [fix_json(f) for f in fixes]


class FixUpdate(BaseModel):
    status: str  # pending | accepted | ignored
    replacement: str | None = None


@app.patch("/api/fixes/{fid}")
def update_fix(fid: int, body: FixUpdate, user: User = Depends(require_role("teacher", "admin")),
               db: Session = Depends(get_db)):
    f = db.get(WordFix, fid)
    if f is None:
        raise HTTPException(404, "Not found")
    get_session_or_404(db, f.session_id, user)  # same access rule as the session
    if body.status not in ("pending", "accepted", "ignored"):
        raise HTTPException(400, "Invalid status")
    rep = (body.replacement or "").strip()
    if body.status == "accepted":
        if not rep or len(rep) > 40 or not rep.replace("-", "").isalpha():
            raise HTTPException(400, "Enter a replacement word (letters only)")
        f.replacement = rep
    else:
        f.replacement = None
    f.status = body.status
    db.commit()
    return fix_json(f)


@app.get("/api/sessions/{sid}/audio")
def get_audio(sid: int, user: User = Depends(require_role("admin")), db: Session = Depends(get_db)):
    s = get_session_or_404(db, sid, user)
    if not s.raw_path or not Path(s.raw_path).exists():
        raise HTTPException(404, "Raw audio file not found")
    audit(db, user, "raw_audio_downloaded", s.title)
    db.commit()
    return FileResponse(s.raw_path, filename=f"session_{s.id}{Path(s.raw_path).suffix}")


@app.post("/api/sessions/{sid}/restore")
def restore(sid: int, user: User = Depends(require_role("admin")), db: Session = Depends(get_db)):
    s = get_session_or_404(db, sid, user)
    s.hidden_by_teacher = False
    db.commit()
    return session_json(db, s, user)


@app.delete("/api/sessions/{sid}")
def delete_session(sid: int, user: User = Depends(require_role("teacher", "admin")),
                   db: Session = Depends(get_db)):
    """Teacher: hides the session (admin keeps the raw audio).  Admin: deletes permanently."""
    s = get_session_or_404(db, sid, user)
    if s.status == "processing":
        raise HTTPException(409, "Wait until processing finishes")
    if user.role == "teacher":
        s.hidden_by_teacher = True
        audit(db, user, "session_hidden", s.title)
        db.commit()
        return {"hidden": sid}
    delete_session_files(s)
    audit(db, user, "session_deleted", s.title)
    db.delete(s)
    db.commit()
    return {"deleted": sid}


app.mount("/", StaticFiles(directory=FRONTEND_DIR, html=True), name="static")
