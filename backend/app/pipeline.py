"""Processing pipeline (runs after the teacher presses Process).
v1:   ffmpeg -> 16 kHz mono WAV -> Whisper (real) -> placeholder NLP
Later: + TitaNet/NeMo diarization, extractive+SHAP, abstractive, YAKE, T5."""
import json
import shutil
import subprocess
from datetime import datetime, timezone

from . import language_id as langid
from . import nlp, notes as notes_mod
from . import speakers
from .config import ASR_ENGINE, CEB_MODEL_DIR, CLEAN_AUDIO, FAKE_AI, PROCESSED_DIR, WHISPER_MODEL
from .textclean import clean_segment, compression_ratio
from .db import SessionLocal
from .notify import admin_ids, notify
from .models import (Enrollment, ClassSession, Flashcard, FlashcardDeck, FlashcardProgress, Keyword, Summary, TeacherVoice, TranscriptSegment)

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


CLEAN_FILTERS = {
    "light": "highpass=f=80,afftdn=nr=12:nf=-35,dynaudnorm=f=150:g=7",
    "strong": "highpass=f=100,lowpass=f=7500,afftdn=nr=20:nf=-30,dynaudnorm=f=150:g=9",
}


def clean_wav(src: str, dst: str, level: str):
    """Noise-reduced copy for Whisper. The untouched wav is still used for Teacher/Student voice labels."""
    r = subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", src, "-af", CLEAN_FILTERS[level], "-ac", "1",
                        "-ar", "16000", "-c:a", "pcm_s16le", dst], capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError("Noise cleanup failed (ffmpeg filter).")


def speech_ratio(chunk, sr):
    """Share of 30 ms frames clearly louder than the quiet floor of this chunk (rough 'is anyone talking' check)."""
    import numpy as np
    hop = int(sr * 0.03)
    n = len(chunk) // hop
    if n < 5:
        return 0.0
    e = np.sqrt(np.mean(chunk[:n * hop].reshape(n, hop) ** 2, axis=1))
    floor = max(float(np.percentile(e, 10)), 1e-4)
    return float(np.mean(e > max(floor * 3.0, 0.006)))


def _whisper():
    if "m" not in _cache:
        import torch
        from transformers import WhisperForConditionalGeneration, WhisperProcessor
        dev = "cuda" if torch.cuda.is_available() else "cpu"
        proc = WhisperProcessor.from_pretrained(WHISPER_MODEL)
        model = WhisperForConditionalGeneration.from_pretrained(WHISPER_MODEL).to(dev).eval()
        _cache["m"] = (proc, model, dev)
    return _cache["m"]


def cut_points(y, sr, max_len=WINDOW, min_len=18):
    """Window boundaries in samples. Instead of cutting every 30 s (which splits words in half and makes Whisper
    guess), each cut is moved to the quietest moment in the last seconds of the window."""
    import numpy as np
    hop = int(sr * 0.02)
    n = len(y) // hop
    if n == 0:
        return [0, len(y)]
    e = np.sqrt(np.mean(y[:n * hop].reshape(n, hop) ** 2, axis=1))
    e = np.convolve(e, np.ones(5) / 5, mode="same")
    cuts, start = [0], 0
    while len(y) - start > max_len * sr:
        lo, hi = (start + min_len * sr) // hop, (start + max_len * sr) // hop
        c = (lo + int(np.argmin(e[lo:hi]))) * hop
        cuts.append(c)
        start = c
    cuts.append(len(y))
    return cuts


def _generate(proc, model, dev, chunk, sr, torch):  # returns (text, looped)
    """Whisper decoding that refuses to loop: stricter settings are tried when the first output repeats itself."""
    feats = proc(chunk, sampling_rate=sr, return_tensors="pt").input_features.to(dev)
    tries = [dict(num_beams=1, no_repeat_ngram_size=6),
             dict(num_beams=3, no_repeat_ngram_size=4, repetition_penalty=1.2),
             dict(do_sample=True, temperature=0.5, no_repeat_ngram_size=3, repetition_penalty=1.3)]
    best = ""
    for kw in tries:
        with torch.no_grad():
            ids = model.generate(feats, task="transcribe", max_new_tokens=220, **kw)
        text = proc.batch_decode(ids, skip_special_tokens=True)[0].strip()
        t, flags = clean_segment(text)
        if t and "loop" not in flags and compression_ratio(text) < 2.4:
            return t, False
        best = best or t
    return best, True  # still repetitive after retries: keep one copy of the looped words, but do not trust it for summaries


def _ceb_share(text):
    p = langid.summarize(langid.analyze(text))
    return p["percent"]["ceb"], p["percent"]["eng"]


def pick_text(wh, ce):
    """Hybrid choice for one window. Whisper is better for English and punctuation, the Cebuano model for Bisaya.
    CTC text wins when Whisper found nothing or when the window sounds Bisaya and the CTC text reads more Bisaya."""
    if not ce:
        return wh
    if not wh:
        return ce
    w_ceb, w_eng = _ceb_share(wh)
    c_ceb, c_eng = _ceb_share(ce)
    if w_eng >= 60:
        return wh
    return ce if (c_ceb >= w_ceb + 10 and c_eng < 40) else wh


def transcribe(wav_path: str, sid=None):
    """Return (segments, duration, shaky). One segment per speech window (<= 30 s, cut at pauses).
    shaky = indexes of windows that looped or were mostly noise: shown in the transcript but kept out of summaries/flashcards."""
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
        return segs, duration, set()

    import torch
    engine = ASR_ENGINE if ASR_ENGINE in ("whisper", "ceb", "hybrid") else "whisper"
    if engine != "ceb":
        proc, model, dev = _whisper()
    cuts = cut_points(y, sr)
    total = len(cuts) - 1
    segs, shaky = [], set()
    for k in range(total):
        a, b = cuts[k], cuts[k + 1]
        _prog(sid, 15 + 65 * k / total, f"Transcribing part {k + 1} of {total}")
        chunk = y[a:b]
        if float(np.sqrt(np.mean(chunk ** 2))) < 0.003 or speech_ratio(chunk, sr) < 0.06:  # silence or noise only: skip
            continue
        wh, loop = "", False
        ce = ""
        if engine in ("whisper", "hybrid"):
            wh, loop = _generate(proc, model, dev, chunk, sr, torch)
        if engine in ("ceb", "hybrid"):
            from . import ctc_engine
            ce, _ = clean_segment(ctc_engine.transcribe_chunk(chunk, sr, CEB_MODEL_DIR))
        text = pick_text(wh, ce) if engine == "hybrid" else (ce if engine == "ceb" else wh)
        if text:
            if loop and text == wh:
                shaky.add(len(segs))
            segs.append((a / sr, b / sr, text))
    return segs, duration, shaky


def run(session_id: int, clean: str | None = None):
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
            level = clean if clean in ("off", "light", "strong") else CLEAN_AUDIO
            asr_wav = dst
            if level in CLEAN_FILTERS and not FAKE_AI:
                _prog(s.id, 10, "Reducing background noise")
                asr_wav = str(PROCESSED_DIR / f"{s.id}_clean.wav")
                clean_wav(dst, asr_wav, level)
            segs, duration, shaky = transcribe(asr_wav, s.id)
            s.duration_sec = duration
            card_ids = [f.id for f in s.flashcards]
            if card_ids:  # a reprocess replaces the cards, so students' "seen" marks for the old ones go too
                db.query(FlashcardProgress).filter(FlashcardProgress.card_id.in_(card_ids)).delete(synchronize_session=False)
            db.query(FlashcardDeck).filter(FlashcardDeck.session_id == s.id).delete(synchronize_session=False)
            for old in (s.segments + s.summaries + s.keywords + s.flashcards + s.fixes):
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
            full = " ".join(t for i, (_, _, t) in enumerate(segs) if i not in shaky)
            _write_notes(db, s, full)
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


def _write_notes(db, s, full):
    """Key sentences (rules) + overview, keywords and flashcards (language model if available, rules otherwise)."""
    ext = nlp.extractive(full)
    db.add(Summary(session_id=s.id, summary_type="extractive", content="\n".join(ext), is_placeholder=False))
    n = notes_mod.build(full, progress=lambda i, k: _prog(s.id, 92 + int(6 * i / max(1, k)), f"Writing the overview ({i + 1}/{k})"))
    if n.overview:
        db.add(Summary(session_id=s.id, summary_type="abstractive", content="\n".join(n.overview), is_placeholder=False))
    else:
        db.add(Summary(session_id=s.id, summary_type="abstractive", is_placeholder=True,
                       content="No overview yet. " + (n.message or "The language model is not connected.")))
    for w, sc in n.keywords:
        db.add(Keyword(session_id=s.id, keyword=w, score=sc, is_placeholder=False))
    for q, a in n.cards:
        db.add(Flashcard(session_id=s.id, question=q, answer=a, is_placeholder=False))


def regen_notes(session_id: int):
    """Rewrite summary, keywords and flashcards from the transcript as it is now (after the teacher's edits). No audio work."""
    db = SessionLocal()
    try:
        s = db.get(ClassSession, session_id)
        if s is None:
            return
        try:
            _prog(s.id, 10, "Reading the transcript")
            full = notes_mod.usable_text([x.text for x in sorted(s.segments, key=lambda x: x.start_time)])
            card_ids = [f.id for f in s.flashcards]
            if card_ids:
                db.query(FlashcardProgress).filter(FlashcardProgress.card_id.in_(card_ids)).delete(synchronize_session=False)
            db.query(FlashcardDeck).filter(FlashcardDeck.session_id == s.id).delete(synchronize_session=False)
            for old in (s.summaries + s.keywords + s.flashcards):
                db.delete(old)
            db.flush()
            _write_notes(db, s, full)
            s.status, s.error = "completed", None
        except Exception as e:
            db.rollback()
            s = db.get(ClassSession, session_id)
            s.status, s.error = "completed", "Could not rewrite the notes: " + str(e)[:200]
        db.commit()
    finally:
        PROGRESS.pop(session_id, None)
        db.close()


def _notify_done(db, s):
    ids = [i for (i,) in db.query(Enrollment.student_id).filter(Enrollment.classroom_id == s.classroom_id)]
    notify(db, [s.teacher_id], "ready", f"“{s.title}” is ready: transcript and summary", f"session:{s.id}")
    notify(db, ids, "lesson", f"New lesson available: {s.title}", f"session:{s.id}")
