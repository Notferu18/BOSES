"""Admin: Language Analytics (share of Bisaya / Filipino / English words) and its accuracy evaluation."""
from collections import Counter, defaultdict
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import PlainTextResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import language_eval as E
from . import language_id as L
from .db import get_db
from .models import ClassSession, Classroom, User
from .security import require_role

router = APIRouter(prefix="/api/admin/language", tags=["language"], dependencies=[Depends(require_role("admin"))])


def _label_session(s):
    texts = [x.text for x in s.segments]
    prior = L.doc_prior(texts)
    labelled = []
    for x in s.segments:
        for w in L.analyze(x.text, prior=prior):
            w["speaker"] = x.speaker_role
            labelled.append(w)
    return labelled


def _pct(counter):
    n = sum(counter[l] for l in L.LANGS)
    return {l: round(100 * counter[l] / n, 1) if n else 0.0 for l in L.LANGS}, n


@router.get("/analytics")
def analytics(db: Session = Depends(get_db)):
    sessions = db.scalars(select(ClassSession).where(ClassSession.status == "completed")
                          .order_by(ClassSession.created_at)).all()
    total = Counter()
    by_class, by_week, by_speaker = defaultdict(Counter), defaultdict(Counter), defaultdict(Counter)
    words = {l: Counter() for l in L.LANGS}
    per_session, unclassified, guessed, all_tokens = [], 0, 0, 0
    names = {c.id: c for c in db.scalars(select(Classroom))}
    for s in sessions:
        lab = _label_session(s)
        if not lab:
            continue
        c = Counter(x["lang"] for x in lab if x["lang"])
        all_tokens += len(lab)
        unclassified += sum(1 for x in lab if not x["lang"])
        guessed += sum(1 for x in lab if x["kind"] == "guess")
        total.update(c)
        cl = names.get(s.classroom_id)
        by_class[(s.classroom_id, cl.name if cl else "-", (cl.subject if cl else "") or "")].update(c)
        monday = (s.created_at - timedelta(days=s.created_at.weekday())).date().isoformat()
        by_week[monday].update(c)
        for x in lab:
            if x["lang"]:
                by_speaker[x["speaker"]][x["lang"]] += 1
                w = x["word"].lower()
                if len(w) > 2 and x["kind"] != "shared":
                    words[x["lang"]][w] += 1
        p, n = _pct(c)
        per_session.append({"id": s.id, "title": s.title, "class_name": cl.name if cl else "-",
                            "date": s.created_at.date().isoformat(), "percent": p, "words": n})
    p, n = _pct(total)
    return {
        "overall": {"percent": p, "words": n, "counts": {l: total[l] for l in L.LANGS},
                    "coverage": round(100 * n / all_tokens, 1) if all_tokens else 0.0,
                    "unclassified": unclassified, "guessed": guessed, "sessions": len(per_session)},
        "by_class": [{"id": k[0], "name": k[1], "subject": k[2], "words": _pct(v)[1], "percent": _pct(v)[0]}
                     for k, v in sorted(by_class.items(), key=lambda kv: -sum(kv[1].values()))],
        "by_week": [{"week": w, "words": _pct(v)[1], "percent": _pct(v)[0]} for w, v in sorted(by_week.items())],
        "by_speaker": [{"speaker": k, "words": _pct(v)[1], "percent": _pct(v)[0]} for k, v in by_speaker.items()],
        "sessions": per_session[::-1],
        "top_words": {l: [w for w, _ in words[l].most_common(8)] for l in L.LANGS},
        "engine": {"wordfreq": L.have_wordfreq(), "cebuano_roots": len(L.roots())},
        "evaluation": E.last_result(),
    }


@router.get("/session/{sid}")
def inspect(sid: int, db: Session = Depends(get_db)):
    """Every word of a transcript with the language the system gave it (for spot checks and the panel demo)."""
    s = db.get(ClassSession, sid)
    if s is None:
        raise HTTPException(404, "Session not found")
    lab = _label_session(s)
    sm = L.summarize(lab)
    return {"id": s.id, "title": s.title, "summary": sm,
            "words": [{"w": x["word"], "l": x["lang"], "k": x["kind"]} for x in lab[:3000]],
            "truncated": len(lab) > 3000}


@router.get("/session/{sid}/gold-template", response_class=PlainTextResponse)
def gold_template(sid: int, db: Session = Depends(get_db)):
    """A transcript pre-tagged by the system, one segment per line, ready for a human to correct.
    Save the corrected file as backend/eval/gold_own_<name>.txt to measure real accuracy."""
    s = db.get(ClassSession, sid)
    if s is None:
        raise HTTPException(404, "Session not found")
    code = {"ceb": "c", "fil": "f", "eng": "e"}
    prior = L.doc_prior([x.text for x in s.segments])
    lines = ["# Correct every tag: c = Bisaya, f = Filipino, e = English, o = name/number (ignored). One segment per line.",
             "# Words you cannot decide: tag them by the language of the sentence. Save as backend/eval/gold_own_<name>.txt"]
    for x in s.segments:
        lines.append(" ".join(f"{w['word']}/{code.get(w['lang'], 'o')}" for w in L.analyze(x.text, prior=prior)))
    return "\n".join(lines) + "\n"


@router.post("/evaluate")
def run_eval():
    return E.full_report()
