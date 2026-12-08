"""Admin: export corrected transcripts + audio clips as a training set for fine-tuning Whisper (see ml/colab)."""
import csv
import tempfile
import zipfile
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session
from starlette.background import BackgroundTask

from .db import get_db
from .models import ClassSession, User, WordFix
from .notify import audit
from .security import require_role
from .textclean import clean_segment, words

router = APIRouter(prefix="/api/admin", tags=["training"])


def _apply_fixes(text: str, fixes):
    """Teacher-accepted spelling fixes are part of the 'correct' text."""
    for f in fixes:
        if f.status == "accepted" and f.replacement:
            text = text.replace(f.word, f.replacement)
    return text


@router.get("/training-export")
def training_export(min_words: int = 3, me: User = Depends(require_role("admin")), db: Session = Depends(get_db)):
    import soundfile as sf
    tmp = Path(tempfile.mkdtemp(prefix="boses_train_"))
    (tmp / "clips").mkdir()
    rows = []
    for s in db.scalars(select(ClassSession).where(ClassSession.status == "completed").order_by(ClassSession.id)):
        if not s.processed_path or not Path(s.processed_path).exists():
            continue
        y, sr = sf.read(s.processed_path, dtype="float32")
        fixes = db.scalars(select(WordFix).where(WordFix.session_id == s.id)).all()
        for k, seg in enumerate(s.segments):
            text, flags = clean_segment(_apply_fixes(seg.text, fixes))
            dur = seg.end_time - seg.start_time
            if not text or "loop" in flags or len(words(text)) < min_words or not (1.0 <= dur <= 30.5):
                continue
            name = f"s{s.id}_{k:04d}.wav"
            sf.write(tmp / "clips" / name, y[int(seg.start_time * sr):int(seg.end_time * sr)], sr, subtype="PCM_16")
            rows.append([f"clips/{name}", text, s.id, seg.speaker_role, round(seg.start_time, 2), round(seg.end_time, 2)])
    if not rows:
        raise HTTPException(404, "No usable clips yet. Process a session first (processed audio and transcript are needed).")
    with open(tmp / "metadata.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["file", "text", "session", "speaker", "start", "end"])
        w.writerows(rows)
    (tmp / "README.txt").write_text(
        "BOSES training export. metadata.csv: one row per clip (16 kHz mono wav, <=30 s) with its transcript.\n"
        "The text is only as good as the teachers' corrections: read it before training. Contains student voices:\n"
        "keep it private and use it only as your consent forms allow (RA 10173).\n", encoding="utf-8")
    zpath = tmp / "boses_training_data.zip"
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
        for p in [tmp / "metadata.csv", tmp / "README.txt", *sorted((tmp / "clips").glob("*.wav"))]:
            z.write(p, p.relative_to(tmp))
    audit(db, me, "training_export", f"{len(rows)} clips")
    db.commit()

    def cleanup():
        import shutil
        shutil.rmtree(tmp, ignore_errors=True)
    return FileResponse(zpath, filename="boses_training_data.zip", media_type="application/zip", background=BackgroundTask(cleanup))
