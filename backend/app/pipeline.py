"""Processing pipeline (runs after the teacher presses Process).
v1:   ffmpeg -> 16 kHz mono WAV -> Whisper (real) -> placeholder NLP
Later: + TitaNet/NeMo diarization, extractive+SHAP, abstractive, YAKE, T5."""
import json
import shutil
import subprocess
from datetime import datetime, timezone

from . import language_id as langid
from . import autofix, nlp, notes as notes_mod
from . import speakers
from .config import (ASR_ENGINE, CEB_ENGINE, CEB_MODEL_DIR, CEB_WHISPER_MODEL, CLEAN_AUDIO, FAKE_AI, PROCESSED_DIR, WHISPER_MODEL)
from .textclean import clean_segment, compression_ratio
from .db import SessionLocal
from .notify import admin_ids, notify
from .models import (Enrollment, ClassSession, Flashcard, FlashcardDeck, FlashcardProgress, Keyword, Summary, TeacherVoice, TranscriptSegment, WordFix)
from .spelling import apply_fixes

WINDOW = 30  # seconds
_cache = {}
PROGRESS = {}  # session id -> (percent, stage); in memory, only used while a session is processing


RUNNING = set()     # session ids this server is working on right now
CANCELLED = set()   # session ids the user asked to stop


class Cancelled(Exception):
    pass


def _prog(sid, pct, stage):
    if sid is not None:
        if sid in CANCELLED:        # checked at every progress step (about every 30 s of audio)
            raise Cancelled()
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


def _whisper(name=None):
    """Load a Whisper-style model once. On a GPU it runs in half precision (half the memory, faster)."""
    name = name or WHISPER_MODEL
    if name not in _cache:
        import torch
        from transformers import WhisperForConditionalGeneration, WhisperProcessor
        dev = "cuda" if torch.cuda.is_available() else "cpu"
        proc = WhisperProcessor.from_pretrained(name)
        model = WhisperForConditionalGeneration.from_pretrained(name, torch_dtype=torch.float16 if dev == "cuda" else torch.float32)
        _cache[name] = (proc, model.to(dev).eval(), dev)
    return _cache[name]


def free_models():
    """Give the GPU back (Whisper, the Cebuano model). Called between passes and after each recording so the
    language model (Ollama) has room for the overview."""
    _cache.clear()
    try:
        from . import ctc_engine
        ctc_engine.unload()
    except Exception:
        pass
    try:
        import gc
        import torch
        gc.collect()
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
    except Exception:
        pass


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
    feats = proc(chunk, sampling_rate=sr, return_tensors="pt").input_features.to(dev).to(model.dtype)
    tries = [dict(num_beams=1, no_repeat_ngram_size=6),
             dict(num_beams=3, no_repeat_ngram_size=4, repetition_penalty=1.2),
             dict(do_sample=True, temperature=0.5, no_repeat_ngram_size=3, repetition_penalty=1.3)]
    best = ""
    for kw in tries:
        with torch.no_grad():
            try:
                ids = model.generate(feats, task="transcribe", max_new_tokens=220, **kw)
            except (ValueError, TypeError, KeyError):   # some fine-tuned models have no task tokens
                ids = model.generate(feats, max_new_tokens=220, **kw)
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


def _flag_for_cebuano(wh, loop):
    """Which pieces should the Cebuano model re-read? Everything except clearly English speech, because Whisper
    often hears Bisaya as Filipino. Empty or looping output is always re-read."""
    if not wh or loop:
        return True
    _, eng = _ceb_share(wh)
    return eng < 70


def _transcribe_router(y, sr, sid):
    """Pass 1: the main Whisper model on every piece (English + Filipino). Pass 2: the Cebuano model on flagged pieces.
    One model in memory at a time. Returns (segs, duration, shaky)."""
    import numpy as np
    import torch
    cuts = cut_points(y, sr, max_len=20, min_len=8)     # shorter pieces than the plain engines: language changes between sentences
    pieces = []
    for k in range(len(cuts) - 1):
        a, b = cuts[k], cuts[k + 1]
        chunk = y[a:b]
        if float(np.sqrt(np.mean(chunk ** 2))) >= 0.003 and speech_ratio(chunk, sr) >= 0.06:
            pieces.append((a, b))
    n = max(1, len(pieces))
    first = []
    proc, model, dev = _whisper()
    for i, (a, b) in enumerate(pieces):
        _prog(sid, 12 + 40 * i / n, f"Transcribing, pass 1 of 2 ({i + 1}/{n})")
        first.append(_generate(proc, model, dev, y[a:b], sr, torch))
    free_models()
    second = {}
    todo = [i for i, (wh, loop) in enumerate(first) if _flag_for_cebuano(wh, loop)]
    if todo and not FAKE_AI:
        try:
            if CEB_ENGINE == "whisper":
                cproc, cmodel, cdev = _whisper(CEB_WHISPER_MODEL)
            for j, i in enumerate(todo):
                _prog(sid, 52 + 28 * j / max(1, len(todo)), f"Reading the Bisaya parts, pass 2 of 2 ({j + 1}/{len(todo)})")
                a, b = pieces[i]
                if CEB_ENGINE == "whisper":
                    second[i] = _generate(cproc, cmodel, cdev, y[a:b], sr, torch)[0]
                else:
                    from . import ctc_engine
                    second[i] = clean_segment(ctc_engine.transcribe_chunk(y[a:b], sr, CEB_MODEL_DIR))[0]
        except Cancelled:
            raise
        except Exception as e:        # the Cebuano model is optional: keep the first pass if it cannot run
            second = {}
            _prog(sid, 80, "Cebuano model unavailable, using pass 1")
        finally:
            free_models()
    segs, shaky = [], set()
    for i, (a, b) in enumerate(pieces):
        wh, loop = first[i]
        text = pick_text(wh, second.get(i, ""))
        if text:
            if loop and text == wh:
                shaky.add(len(segs))
            segs.append((a / sr, b / sr, text))
    return segs, len(y) / sr, shaky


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
    engine = ASR_ENGINE if ASR_ENGINE in ("whisper", "ceb", "hybrid", "router") else "whisper"
    if engine == "router":
        return _transcribe_router(y, sr, sid)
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
    RUNNING.add(session_id)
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
            try:
                segs, duration, shaky = transcribe(asr_wav, s.id)
            finally:
                free_models()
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
            _prog(s.id, 88, "Fixing Bisaya spelling")
            try:  # optional: never blocks the transcript
                autofix.run(db, s.id, [t for i, (_, _, t) in enumerate(segs) if i not in shaky])
            except Exception:
                pass
            _prog(s.id, 92, "Writing summary, keywords and flashcards")
            full = " ".join(t for i, (_, _, t) in enumerate(segs) if i not in shaky)
            full = apply_fixes(full, db.query(WordFix).filter(WordFix.session_id == s.id).all())
            _write_notes(db, s, full)
            s.status = "completed"
            s.error = None
            s.processed_at = datetime.now(timezone.utc).replace(tzinfo=None)
            _notify_done(db, s)
        except Cancelled:
            db.rollback()
            s = db.get(ClassSession, session_id)
            s.status, s.error = "failed", "Cancelled. Press Retry processing to start again."
        except Exception as e:  # keep the message short and free of transcript text
            s.status = "failed"
            s.error = str(e)[:400]
            notify(db, [s.teacher_id] + admin_ids(db), "failed", f"“{s.title}” failed to process", f"session:{s.id}")
        db.commit()
    finally:
        PROGRESS.pop(session_id, None)
        RUNNING.discard(session_id)
        CANCELLED.discard(session_id)
        db.close()


def _write_notes(db, s, full, part="all"):
    """part: summary (key sentences, overview, keywords) | cards (flashcards) | all.
    The overview, keywords and cards come from the language model if it is running, otherwise from the rules."""
    n = notes_mod.build(full, progress=lambda i, k: _prog(s.id, 92 + int(6 * i / max(1, k)), f"Writing the notes ({i + 1}/{k})"))
    if part in ("all", "summary"):
        ext = n.key_sentences if len(n.key_sentences) >= 2 else nlp.extractive(full)
        db.add(Summary(session_id=s.id, summary_type="extractive", content="\n".join(ext), is_placeholder=False))
        if n.overview:
            db.add(Summary(session_id=s.id, summary_type="abstractive", content="\n".join(n.overview), is_placeholder=False))
        else:
            db.add(Summary(session_id=s.id, summary_type="abstractive", is_placeholder=True,
                           content="No overview yet. " + (n.message or "The language model is not connected.")))
        for w, sc in n.keywords:
            db.add(Keyword(session_id=s.id, keyword=w, score=sc, is_placeholder=False))
    if part in ("all", "cards"):
        for q, a in n.cards:
            db.add(Flashcard(session_id=s.id, question=q, answer=a, is_placeholder=False))


def regen_notes(session_id: int, part: str = "all"):
    """Rewrite the summary side and/or the flashcards from the transcript as it is now (after the teacher's edits). No audio work."""
    RUNNING.add(session_id)
    db = SessionLocal()
    try:
        s = db.get(ClassSession, session_id)
        if s is None:
            return
        try:
            _prog(s.id, 10, "Reading the transcript")
            full = notes_mod.usable_text([x.text for x in sorted(s.segments, key=lambda x: x.start_time)])
            full = apply_fixes(full, db.query(WordFix).filter(WordFix.session_id == s.id).all())
            old = []
            if part in ("all", "cards"):
                card_ids = [f.id for f in s.flashcards]
                if card_ids:
                    db.query(FlashcardProgress).filter(FlashcardProgress.card_id.in_(card_ids)).delete(synchronize_session=False)
                db.query(FlashcardDeck).filter(FlashcardDeck.session_id == s.id).delete(synchronize_session=False)
                old += list(s.flashcards)
            if part in ("all", "summary"):
                old += list(s.summaries) + list(s.keywords)
            for o in old:
                db.delete(o)
            db.flush()
            _write_notes(db, s, full, part)
            s.status, s.error = "completed", None
        except Cancelled:
            db.rollback()
            s = db.get(ClassSession, session_id)
            s.status, s.error = "completed", None          # the old notes are still there
        except Exception as e:
            db.rollback()
            s = db.get(ClassSession, session_id)
            s.status, s.error = "completed", "Could not rewrite the notes: " + str(e)[:200]
        db.commit()
    finally:
        PROGRESS.pop(session_id, None)
        RUNNING.discard(session_id)
        CANCELLED.discard(session_id)
        db.close()


def _notify_done(db, s):
    ids = [i for (i,) in db.query(Enrollment.student_id).filter(Enrollment.classroom_id == s.classroom_id)]
    notify(db, [s.teacher_id], "ready", f"“{s.title}” is ready: transcript and summary", f"session:{s.id}")
    notify(db, ids, "lesson", f"New lesson available: {s.title}", f"session:{s.id}")
