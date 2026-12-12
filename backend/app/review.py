"""Teacher review of a transcript: edit lines, check the words the engine was unsure of, confirm."""
import json
import re
from collections import Counter

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import confidence, llm, pipeline
from .common import get_session_or_404, session_json
from .db import get_db
from .models import SegmentConfidence, SessionReview, TranscriptSegment, User, WordFix
from .notify import audit
from .security import require_role
from .spelling import apply_fixes

router = APIRouter()
STAFF = require_role("teacher", "admin")


def _seg(db: Session, seg_id: int, user: User):
    x = db.get(TranscriptSegment, seg_id)
    if x is None:
        raise HTTPException(404, "Not found")
    return x, get_session_or_404(db, x.session_id, user)      # same access rule as the session


def _unconfirm(s):
    if s.review:
        s.review = None


class SegmentUpdate(BaseModel):
    text: str | None = None
    speaker: str | None = None


@router.patch("/api/segments/{seg_id}")
def edit_segment(seg_id: int, body: SegmentUpdate, user: User = Depends(STAFF), db: Session = Depends(get_db)):
    x, s = _seg(db, seg_id, user)
    if body.speaker is not None:
        if body.speaker not in ("Teacher", "Student"):
            raise HTTPException(400, "Speaker must be Teacher or Student")
        x.speaker_role = body.speaker
    if body.text is not None:
        t = re.sub(r"\s+", " ", body.text).strip()
        if not t or len(t) > 4000:
            raise HTTPException(400, "The line cannot be empty")
        x.text = t
    _unconfirm(s)
    db.commit()
    return {"id": x.id, "text": x.text, "speaker": x.speaker_role}


@router.post("/api/sessions/{sid}/confirm")
def confirm(sid: int, bg: BackgroundTasks, user: User = Depends(STAFF), db: Session = Depends(get_db)):
    """The teacher checked the transcript: remember it, then rewrite the overview, keywords and flashcards from it."""
    s = get_session_or_404(db, sid, user)
    if s.status != "completed":
        raise HTTPException(409, "Process the recording first")
    if s.review:
        s.review = None
        db.flush()
    db.add(SessionReview(session_id=s.id, reviewer_id=user.id))
    s.status, s.error = "processing", None
    audit(db, user, "transcript_confirmed", s.title)
    db.commit()
    db.refresh(s)
    bg.add_task(pipeline.regen_notes, s.id, "all")
    return session_json(db, s, user)


# ---------- words the engine was unsure of ----------

def _roots():
    try:
        from . import spelling
        return spelling._roots()
    except Exception:
        return []


def _vocab(s):
    c = Counter()
    for x in s.segments:
        c.update(confidence.norm(w) for w in confidence.LETTERS.findall(x.text))
    return c


@router.get("/api/segments/{seg_id}/suggest")
def suggest(seg_id: int, word: str, ai: bool = False, user: User = Depends(STAFF), db: Session = Depends(get_db)):
    """Possible replacements for one unsure word. ai=true also asks the local language model, using the lines around it."""
    x, s = _seg(db, seg_id, user)
    fixes = db.scalars(select(WordFix).where(WordFix.session_id == s.id)).all()
    text = apply_fixes(x.text, fixes)
    alt = x.conf.alt_text if x.conf else None
    out = confidence.suggest(word, text, alt, _vocab(s), _roots())
    note = None
    if ai:
        ok, msg = llm.status()
        if not ok:
            note = msg
        else:
            segs = list(s.segments)
            i = next((k for k, q in enumerate(segs) if q.id == x.id), 0)
            before = " ".join(q.text for q in segs[max(0, i - 2):i])
            after = " ".join(q.text for q in segs[i + 1:i + 3])
            try:
                for o in confidence.ai_options(word, before, text, after, [m["text"] for m in out], llm):
                    if all(m["text"].lower() != o for m in out):
                        out.append({"text": o, "source": "AI, from the sentences around it"})
            except Exception:
                note = "The AI did not answer. Try again."
    return {"word": word, "options": out, "note": note}


class WordAction(BaseModel):
    word: str
    action: str                 # accept | keep
    replacement: str | None = None
    everywhere: bool = False    # every line of this recording, not only this one


def _swap(text: str, word: str, rep: str):
    pat = re.compile(r"(?<![A-Za-zñÑ])" + re.escape(word) + r"(?![A-Za-zñÑ])", re.IGNORECASE)
    return pat.subn(lambda m: rep[:1].upper() + rep[1:] if m.group(0)[:1].isupper() else rep, text)


@router.post("/api/segments/{seg_id}/word")
def check_word(seg_id: int, body: WordAction, user: User = Depends(STAFF), db: Session = Depends(get_db)):
    """The teacher decides about one flagged word: use a replacement, or keep it as it is."""
    x, s = _seg(db, seg_id, user)
    n = confidence.norm(body.word)
    if not n:
        raise HTTPException(400, "Not a word")
    rep = (body.replacement or "").strip()
    if body.action == "accept":
        if not rep or len(rep) > 40 or not re.fullmatch(r"[A-Za-zñÑ]+(?:['\-][A-Za-zñÑ]+)*", rep):
            raise HTTPException(400, "Enter a replacement word (letters only)")
    elif body.action != "keep":
        raise HTTPException(400, "action must be accept or keep")
    targets = list(s.segments) if body.everywhere else [x]
    changed = 0
    for q in targets:
        if body.action == "accept":
            q.text, k = _swap(q.text, body.word, rep)
            changed += k
        if body.everywhere or q.id == x.id:
            c = q.conf
            if c is None and q.id == x.id:
                c = SegmentConfidence(segment_id=q.id, words_json="[]")
                db.add(c)
                q.conf = c
            if c is not None:
                done = set(json.loads(c.resolved_json or "[]"))
                done.add(n)
                c.resolved_json = json.dumps(sorted(done))
    if changed:
        _unconfirm(s)
    db.commit()
    audit(db, user, "word_checked", f"{body.action} {body.word}" + (f" -> {rep}" if rep else ""))
    return {"changed": changed, "lines": [{"id": q.id, "text": q.text} for q in targets if body.action == "accept"]}
