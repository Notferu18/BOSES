"""Processing pipeline (runs after the teacher presses Process).
v1:   ffmpeg -> 16 kHz mono WAV -> Whisper (real) -> placeholder NLP
Later: + TitaNet/NeMo diarization, extractive+SHAP, abstractive, YAKE, T5."""
import json
import shutil
import subprocess
from datetime import datetime, timezone

from . import language_id as langid
from . import nlp_placeholder as nlp
from . import speakers
from .config import FAKE_AI, PROCESSED_DIR, WHISPER_MODEL
from .db import SessionLocal
from .notify import admin_ids, notify
from .models import (Enrollment, ClassSession, Flashcard, Keyword, Summary, TeacherVoice, TranscriptSegment)

WINDOW = 30  # seconds
_cache = {}
PROGRESS = {}  # session id -> (percent, stage); in memory, only used while a session is processing


def _prog(sid, pct, stage):
    if sid is not None:
        PROGRESS[sid] = (int(pct), stage)


def convert_to_wav(src: str, dst: str):
    if shutil.which("ffmpeg") is None:
        raise RuntimeError("ffmpeg not found. Install it and reopen the terminal.")
    r = subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", src, "-vn", "-ac", "1",
                        "-ar", "16000", "-c:a", "pcm_s16le", dst], capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError("Could not read the audio file (ffmpeg failed).")


def _whisper():
    if "m" not in _cache:
        import torch
        from transformers import WhisperForConditionalGeneration, WhisperProcessor
        dev = "cuda" if torch.cuda.is_available() else "cpu"
        proc = WhisperProcessor.from_pretrained(WHISPER_MODEL)
        model = WhisperForConditionalGeneration.from_pretrained(WHISPER_MODEL).to(dev).eval()
        _cache["m"] = (proc, model, dev)
    return _cache["m"]


def transcribe(wav_path: str, sid=None):
    """Return (segments, duration). Each segment = one 30 s window."""
    import numpy as np
    import soundfile as sf
    y, sr = sf.read(wav_path, dtype="float32")
    duration = len(y) / sr
    if FAKE_AI:
        segs = []
        _prog(sid, 60, "Transcribing")
        for i, start in enumerate(range(0, int(duration) + 1, WINDOW)):
            if start >= duration:
                break
            segs.append((float(start), float(min(start + WINDOW, duration)),
                         f"[fake transcript window {i + 1}] Today we will discuss database management. "
                         "Ang atong topic karon kay about sa database normalization."))
        return segs, duration

    import torch
    proc, model, dev = _whisper()
    step = WINDOW * sr
    segs = []
    total = max(1, -(-len(y) // step))
    for i in range(0, len(y), step):
        _prog(sid, 15 + 65 * (i // step) / total, f"Transcribing part {i // step + 1} of {total}")
        chunk = y[i:i + step]
        if float(np.sqrt(np.mean(chunk ** 2))) < 0.003:  # near silence: skip to avoid made-up text
            continue
        feats = proc(chunk, sampling_rate=sr, return_tensors="pt").input_features.to(dev)
        with torch.no_grad():
            ids = model.generate(feats, task="transcribe")
        text = proc.batch_decode(ids, skip_special_tokens=True)[0].strip()
        if text:
            segs.append((i / sr, min((i + step) / sr, duration), text))
    return segs, duration


def run(session_id: int):
    db = SessionLocal()
    try:
        s = db.get(ClassSession, session_id)
        if s is None:
            return
        try:
            _prog(s.id, 5, "Preparing the audio")
            dst = str(PROCESSED_DIR / f"{s.id}_16k.wav")
            convert_to_wav(s.raw_path, dst)
            s.processed_path = dst
            segs, duration = transcribe(dst, s.id)
            s.duration_sec = duration
            for old in (s.segments + s.summaries + s.keywords + s.flashcards):
                db.delete(old)
            db.flush()
            _prog(s.id, 82, "Labeling Teacher and Student voices")
            roles = ["Unlabeled"] * len(segs)
            voice = db.query(TeacherVoice).filter(TeacherVoice.user_id == s.teacher_id).first()
            if voice and speakers.enabled() and segs:
                try:  # labeling is optional: if it fails the transcript is still delivered
                    roles = speakers.label_segments(segs, speakers.windows(dst, json.loads(voice.embedding)))
                except Exception:
                    pass
            try:  # language tags per segment, e.g. "ceb:62,eng:30,fil:8" (optional: never blocks the transcript)
                prior = langid.doc_prior([t for _, _, t in segs])
                tags = [langid.tag_string(langid.summarize(langid.analyze(t, prior=prior))) for _, _, t in segs]
            except Exception:
                tags = [None] * len(segs)
            for (a, b, t), role, tag in zip(segs, roles, tags):
                db.add(TranscriptSegment(session_id=s.id, start_time=a, end_time=b,
                                         speaker_role=role, language_tags=tag or None, text=t))
            _prog(s.id, 92, "Writing summary, keywords and flashcards")
            full = " ".join(t for _, _, t in segs)
            ext = nlp.extractive(full)
            db.add(Summary(session_id=s.id, summary_type="extractive", content="\n".join(ext)))
            db.add(Summary(session_id=s.id, summary_type="abstractive",
                           content="Abstractive overview model is not connected yet (placeholder)."))
            kws, kw_placeholder = nlp.keywords(full)
            for w, sc in kws:
                db.add(Keyword(session_id=s.id, keyword=w, score=sc, is_placeholder=kw_placeholder))
            for q, a in nlp.flashcards(full, kws):
                db.add(Flashcard(session_id=s.id, question=q, answer=a))
            s.status = "completed"
            s.error = None
            s.processed_at = datetime.now(timezone.utc).replace(tzinfo=None)
            _notify_done(db, s)
        except Exception as e:  # keep the message short and free of transcript text
            s.status = "failed"
            s.error = str(e)[:400]
            notify(db, [s.teacher_id] + admin_ids(db), "failed", f"“{s.title}” failed to process", f"session:{s.id}")
        db.commit()
    finally:
        PROGRESS.pop(session_id, None)
        db.close()


def _notify_done(db, s):
    ids = [i for (i,) in db.query(Enrollment.student_id).filter(Enrollment.classroom_id == s.classroom_id)]
    notify(db, [s.teacher_id], "ready", f"“{s.title}” is ready: transcript and summary", f"session:{s.id}")
    notify(db, ids, "lesson", f"New lesson available: {s.title}", f"session:{s.id}")
