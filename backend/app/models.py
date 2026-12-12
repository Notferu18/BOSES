from datetime import datetime, timezone

from sqlalchemy import (Boolean, DateTime, Float, ForeignKey, Integer, String, Text,
                        UniqueConstraint)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


def now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(190), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(20))  # teacher | student | admin
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class Classroom(Base):
    """A subject/class that a teacher creates. Students join it with `code`."""
    __tablename__ = "classrooms"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    teacher_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    name: Mapped[str] = mapped_column(String(160))
    subject: Mapped[str | None] = mapped_column(String(120), nullable=True)
    code: Mapped[str] = mapped_column(String(12), unique=True, index=True)
    is_open: Mapped[bool] = mapped_column(Boolean, default=True)  # can students join with the code?
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)

    sessions = relationship("ClassSession", cascade="all, delete-orphan")
    enrollments = relationship("Enrollment", cascade="all, delete-orphan")


class Enrollment(Base):
    __tablename__ = "enrollments"
    __table_args__ = (UniqueConstraint("classroom_id", "student_id", name="uq_enroll"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    classroom_id: Mapped[int] = mapped_column(ForeignKey("classrooms.id"), index=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    joined_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class ClassSession(Base):
    __tablename__ = "class_sessions"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    classroom_id: Mapped[int] = mapped_column(ForeignKey("classrooms.id"), index=True)
    teacher_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    title: Mapped[str] = mapped_column(String(200))
    raw_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    processed_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="recorded")  # recorded|processing|completed|failed
    error: Mapped[str | None] = mapped_column(String(500), nullable=True)
    duration_sec: Mapped[float | None] = mapped_column(Float, nullable=True)
    hidden_by_teacher: Mapped[bool] = mapped_column(Boolean, default=False)  # soft delete: admin keeps the audio
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    processed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    segments = relationship("TranscriptSegment", cascade="all, delete-orphan", order_by="TranscriptSegment.start_time")
    summaries = relationship("Summary", cascade="all, delete-orphan")
    keywords = relationship("Keyword", cascade="all, delete-orphan")
    flashcards = relationship("Flashcard", cascade="all, delete-orphan")
    fixes = relationship("WordFix", cascade="all, delete-orphan")
    review = relationship("SessionReview", uselist=False, cascade="all, delete-orphan")


class SessionReview(Base):
    """The teacher checked the transcript and confirmed it. A reprocess or a later edit removes this row."""
    __tablename__ = "session_reviews"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("class_sessions.id"), unique=True, index=True)
    reviewer_id: Mapped[int] = mapped_column(Integer)
    reviewed_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class TranscriptSegment(Base):
    __tablename__ = "transcript_segments"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("class_sessions.id"), index=True)
    start_time: Mapped[float] = mapped_column(Float)
    end_time: Mapped[float] = mapped_column(Float)
    speaker_role: Mapped[str] = mapped_column(String(30), default="Unlabeled")
    language_tags: Mapped[str | None] = mapped_column(String(80), nullable=True)
    text: Mapped[str] = mapped_column(Text)

    conf = relationship("SegmentConfidence", uselist=False, cascade="all, delete-orphan")


class SegmentConfidence(Base):
    """How sure the speech engine was about each word of one transcript line, and what the other engine heard there.
    Used only to point the teacher at words worth checking. Nothing is changed automatically."""
    __tablename__ = "segment_confidence"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    segment_id: Mapped[int] = mapped_column(ForeignKey("transcript_segments.id"), unique=True, index=True)
    words_json: Mapped[str] = mapped_column(Text, default="[]")      # [[word, confidence 0-1], ...] in spoken order
    alt_text: Mapped[str | None] = mapped_column(Text, nullable=True)  # the same stretch as heard by the other engine
    resolved_json: Mapped[str] = mapped_column(Text, default="[]")   # words the teacher already checked


class Summary(Base):
    __tablename__ = "summaries"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("class_sessions.id"), index=True)
    summary_type: Mapped[str] = mapped_column(String(20))  # extractive | abstractive
    content: Mapped[str] = mapped_column(Text)
    is_placeholder: Mapped[bool] = mapped_column(Boolean, default=True)


class Keyword(Base):
    __tablename__ = "keywords"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("class_sessions.id"), index=True)
    keyword: Mapped[str] = mapped_column(String(120))
    score: Mapped[float] = mapped_column(Float, default=0)
    is_placeholder: Mapped[bool] = mapped_column(Boolean, default=True)


class Flashcard(Base):
    __tablename__ = "flashcards"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("class_sessions.id"), index=True)
    question: Mapped[str] = mapped_column(Text)
    answer: Mapped[str] = mapped_column(Text)
    is_placeholder: Mapped[bool] = mapped_column(Boolean, default=True)


class WordFix(Base):
    """A Bisaya word the dictionary check did not recognise. The teacher accepts a replacement or ignores it."""
    __tablename__ = "word_fixes"
    __table_args__ = (UniqueConstraint("session_id", "word"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("class_sessions.id"), index=True)
    word: Mapped[str] = mapped_column(String(60))
    suggestions: Mapped[str] = mapped_column(String(300), default="")  # comma separated
    status: Mapped[str] = mapped_column(String(12), default="pending")  # pending | accepted | ignored
    replacement: Mapped[str | None] = mapped_column(String(60), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class TeacherVoice(Base):
    """Teacher voice profile = a numeric embedding only. The enrolment audio is deleted right after."""
    __tablename__ = "teacher_voices"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), unique=True, index=True)
    embedding: Mapped[str] = mapped_column(Text)  # JSON list of floats
    voiced_seconds: Mapped[float] = mapped_column(Float, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class ConsentForm(Base):
    """A signed consent form (PDF) uploaded by the person it belongs to (or by a teacher for parents)."""
    __tablename__ = "consent_forms"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    kind: Mapped[str] = mapped_column(String(20), index=True)  # principal | teacher | parent | student
    uploader_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    classroom_id: Mapped[int | None] = mapped_column(ForeignKey("classrooms.id"), nullable=True, index=True)
    label: Mapped[str | None] = mapped_column(String(160), nullable=True)  # e.g. the student a parent form covers
    file_name: Mapped[str] = mapped_column(String(200))
    stored_path: Mapped[str] = mapped_column(String(500))
    size_bytes: Mapped[int] = mapped_column(Integer, default=0)
    uploaded_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class FlashcardDeck(Base):
    """Publication state of one session's flashcards. No row = draft (students cannot see it yet)."""
    __tablename__ = "flashcard_decks"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("class_sessions.id"), unique=True, index=True)
    status: Mapped[str] = mapped_column(String(12), default="draft")  # draft | published
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class FlashcardProgress(Base):
    """A student has opened (flipped) a card. One row per student and card; used for the leaderboard."""
    __tablename__ = "flashcard_progress"
    __table_args__ = (UniqueConstraint("student_id", "card_id", name="uq_card_seen"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    card_id: Mapped[int] = mapped_column(ForeignKey("flashcards.id"), index=True)
    seen_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class EmailCode(Base):
    """A pending 6-digit code for verifying an email address or resetting a password. A user with a pending
    'verify' row has not confirmed their email yet (accounts that existed before have no row = verified)."""
    __tablename__ = "email_codes"
    __table_args__ = (UniqueConstraint("user_id", "purpose", name="uq_code_user_purpose"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    purpose: Mapped[str] = mapped_column(String(10))  # verify | reset
    code_hash: Mapped[str] = mapped_column(String(64))
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    sent_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class Notification(Base):
    __tablename__ = "notifications"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    kind: Mapped[str] = mapped_column(String(20))  # ready | failed | lesson | deck | joined | pending
    text: Mapped[str] = mapped_column(String(300))
    link: Mapped[str | None] = mapped_column(String(60), nullable=True)  # session:12 | nav:users
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now, index=True)
    read_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class UserPref(Base):
    """Per-account settings (notification toggles, density, interface language) kept as JSON."""
    __tablename__ = "user_prefs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), unique=True, index=True)
    data: Mapped[str] = mapped_column(Text, default="{}")


class AuditLog(Base):
    """Who did what, for the administrator's Activity Log (RA 10173 accountability)."""
    __tablename__ = "audit_log"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    user_name: Mapped[str] = mapped_column(String(120), default="")
    action: Mapped[str] = mapped_column(String(40), index=True)
    detail: Mapped[str] = mapped_column(String(300), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now, index=True)
