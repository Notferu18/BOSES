"""Shared helpers: JSON shapes, visibility rules, file cleanup."""
import json
import secrets
from pathlib import Path

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .models import ClassSession, Classroom, Enrollment, FlashcardDeck, User, WordFix
from .config import STUDENT_TRANSCRIPT
from .spelling import apply_fixes

CODE_CHARS = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # no 0/O/1/I to avoid typing mistakes


def new_code(db: Session) -> str:
    while True:
        code = "".join(secrets.choice(CODE_CHARS) for _ in range(6))
        if db.scalar(select(Classroom.id).where(Classroom.code == code)) is None:
            return code


def user_json(u: User):
    return {"id": u.id, "name": u.name, "email": u.email, "role": u.role,
            "is_active": u.is_active, "created_at": u.created_at.isoformat() + "Z"}


def is_enrolled(db: Session, class_id: int, student_id: int) -> bool:
    return db.scalar(select(Enrollment.id).where(Enrollment.classroom_id == class_id,
                                                 Enrollment.student_id == student_id)) is not None


def class_json(db: Session, c: Classroom, viewer: User):
    teacher = db.get(User, c.teacher_id)
    d = {"id": c.id, "name": c.name, "subject": c.subject,
         "teacher_name": teacher.name if teacher else "-"}
    visible = select(func.count()).select_from(ClassSession).where(
        ClassSession.classroom_id == c.id, ClassSession.hidden_by_teacher.is_(False))
    if viewer.role == "student":
        visible = visible.where(ClassSession.status == "completed")
    d["session_count"] = db.scalar(visible) or 0
    if viewer.role in ("teacher", "admin"):
        d["code"] = c.code
        d["is_open"] = c.is_open
        d["student_count"] = db.scalar(select(func.count()).select_from(Enrollment)
                                       .where(Enrollment.classroom_id == c.id)) or 0
    return d


def fix_json(f):
    return {"id": f.id, "word": f.word, "suggestions": [x for x in f.suggestions.split(",") if x],
            "status": f.status, "replacement": f.replacement}


def deck_status(db: Session, sid: int) -> str:
    st = db.scalar(select(FlashcardDeck.status).where(FlashcardDeck.session_id == sid))
    return st or "draft"


def session_json(db: Session, s: ClassSession, viewer: User, detail: bool = False):
    c = db.get(Classroom, s.classroom_id)
    d = {"id": s.id, "title": s.title, "classroom_id": s.classroom_id,
         "class_name": c.name if c else "-", "status": s.status, "error": s.error,
         "duration_sec": s.duration_sec, "created_at": s.created_at.isoformat() + "Z",
         "flashcard_count": len(s.flashcards), "deck_status": deck_status(db, s.id),
         "reviewed": bool(s.review), "reviewed_at": (s.review.reviewed_at.isoformat() + "Z") if s.review else None}
    if viewer.role == "student" and d["deck_status"] != "published":
        d["flashcard_count"] = 0
    if s.status == "processing":
        from .pipeline import PROGRESS
        pct, stage = PROGRESS.get(s.id, (3, "Starting"))
        d["progress"] = {"percent": pct, "stage": stage}
    if viewer.role != "student":
        d["hidden"] = s.hidden_by_teacher
        d["has_audio"] = bool(s.raw_path and Path(s.raw_path).exists())
    if viewer.role == "admin":
        teacher = db.get(User, s.teacher_id)
        d["teacher_name"] = teacher.name if teacher else "-"
        d["raw_bytes"] = Path(s.raw_path).stat().st_size if d["has_audio"] and s.raw_path else 0
    if detail:
        fixes = db.scalars(select(WordFix).where(WordFix.session_id == s.id).order_by(WordFix.id)).all()
        d["segments"] = [{"id": x.id, "start": x.start_time, "end": x.end_time, "speaker": x.speaker_role,
                          "text": apply_fixes(x.text, fixes), "langs": x.language_tags} for x in s.segments]
        if viewer.role != "student":             # words the speech engine was unsure of, for the Needs review list
            from .confidence import low_words
            for seg, x in zip(d["segments"], s.segments):
                if x.conf:
                    try:
                        w = low_words(json.loads(x.conf.words_json or "[]"), seg["text"], json.loads(x.conf.resolved_json or "[]"))
                    except ValueError:
                        w = []
                    if w:
                        seg["words"] = w
        if viewer.role == "student" and not STUDENT_TRANSCRIPT:
            d["segments"], d["transcript_hidden"] = [], True
        d["corrections"] = sum(1 for f in fixes if f.status == "accepted")
        if viewer.role != "student":
            d["fixes"] = [fix_json(f) for f in fixes]
        d["summaries"] = [{"type": x.summary_type, "content": x.content,
                           "placeholder": x.is_placeholder} for x in s.summaries]
        d["keywords"] = [{"keyword": x.keyword, "score": x.score, "placeholder": x.is_placeholder}
                         for x in sorted(s.keywords, key=lambda k: k.score)]
        d["flashcards"] = [{"id": x.id, "question": x.question, "answer": x.answer} for x in s.flashcards]
        if viewer.role == "student" and d["deck_status"] != "published":
            d["flashcards"] = []
    return d


def can_view_session(db: Session, user: User, s: ClassSession) -> bool:
    if user.role == "admin":
        return True
    if s.hidden_by_teacher:
        return False
    if user.role == "teacher":
        return s.teacher_id == user.id
    return s.status == "completed" and is_enrolled(db, s.classroom_id, user.id)


def get_session_or_404(db: Session, sid: int, user: User) -> ClassSession:
    s = db.get(ClassSession, sid)
    if s is None or not can_view_session(db, user, s):
        raise HTTPException(404, "Session not found")
    return s


def delete_session_files(s: ClassSession):
    for p in (s.raw_path, s.processed_path):
        if p:
            Path(p).unlink(missing_ok=True)
