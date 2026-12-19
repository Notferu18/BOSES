"""Processing pipeline (runs after the teacher presses Process).
v1:   ffmpeg -> 16 kHz mono WAV -> Whisper (real) -> placeholder NLP
Later: + TitaNet/NeMo diarization, extractive+SHAP, abstractive, YAKE, T5."""
from typing import Any
import json
import math
import shutil
import subprocess
import threading
from datetime import datetime, timezone
from pathlib import Path

from . import language_id as langid
from . import autofix, nlp, notes as notes_mod
from . import speakers
from .config import (ASR_ENGINE, CEB_ENGINE, CEB_MODEL_DIR, CEB_WHISPER_MODEL, CLEAN_AUDIO, DROP_UNSURE, FAKE_AI, PROCESSED_DIR,
                     STORAGE_DIR, UNSURE_BELOW, UNSURE_RUN, WHISPER_MODEL)
from .textclean import clean_segment, compression_ratio, looks_gibberish
from .db import SessionLocal
from .notify import admin_ids, notify
from .models import (Enrollment, ClassSession, Flashcard, FlashcardDeck, FlashcardProgress, Keyword, SegmentConfidence, Summary, TeacherVoice, TranscriptSegment, WordFix)
from .spelling import apply_fixes

WINDOW = 30  # seconds
_cache = {}
PROGRESS = {}  # session id -> (percent, stage); in memory, only used while a session is processing


RUNNING = set()     # session ids this server is working on right now
CANCELLED = set()   # session ids the user asked to stop
_GPU = threading.Lock()   # one job at a time: two speech models do not fit on the GPU together, and one job's
                          # free_models() would unload the models the other job is still using


def _wait_turn(sid):
    """Queue behind any job already using the GPU. Still cancellable while waiting."""
    while not _GPU.acquire(timeout=2):
        _prog(sid, 1, "Waiting for another recording to finish")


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
    r = subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-protocol_whitelist", "file,pipe", "-i", src, "-vn", "-ac", "1",
                        "-ar", "16000", "-c:a", "pcm_s16le", dst], capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError("Could not read the audio file (ffmpeg failed).")


CLEAN_FILTERS = {
    "light": "highpass=f=80,afftdn=nr=12:nf=-35,dynaudnorm=f=150:g=7",
    "strong": "highpass=f=100,lowpass=f=7500,afftdn=nr=20:nf=-30,dynaudnorm=f=150:g=9",
}


def clean_wav(src: str, dst: str, level: str):
    """Noise-reduced copy for Whisper. The untouched wav is still used for Teacher/Student voice labels."""
    r = subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-protocol_whitelist", "file,pipe", "-i", src, "-af", CLEAN_FILTERS[level], "-ac", "1",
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
        model: Any = WhisperForConditionalGeneration.from_pretrained(name, torch_dtype=torch.float16 if dev == "cuda" else torch.float32)
        _cache[name] = (proc, model.to(dev).eval(), dev)   # Any: transformers' stubs mistype .to()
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


_CONF_OK = [True]


def _piece_words(proc, out, model, torch):
    """Confidence per word from a generate() output that kept its scores. Returns [] if anything about it is unusual."""
    from .confidence import words_from_tokens
    if not getattr(out, "scores", None):
        return []
    # Done on the CPU on purpose: if the scores and tokens do not line up, on the GPU that is a "device-side assert"
    # that breaks CUDA for the rest of the run; on the CPU it is an ordinary error that is caught below.
    seq = out.sequences.cpu()
    scores = tuple(s.float().cpu() for s in out.scores)
    beams = getattr(out, "beam_indices", None)
    beams = beams.cpu() if beams is not None else None
    ts = model.compute_transition_scores(seq, scores, beam_indices=beams, normalize_logits=beams is None)[0]
    n = int(ts.shape[0])
    ids = seq[0][-n:].tolist()
    tok = proc.tokenizer
    special = set(tok.all_special_ids)
    pieces, lps = [], []
    for i, l in zip(ids, ts.tolist()):
        if i in special or not math.isfinite(l):
            continue
        pieces.append(tok.convert_tokens_to_string([tok.convert_ids_to_tokens(i)]))
        lps.append(l)
    return words_from_tokens(pieces, lps)


def _raise_if_cuda(e):
    """GPU errors are never 'unusual output': once CUDA reports one it stays broken, so fail right here with the real cause."""
    if "CUDA" in str(e) or "cuda" in type(e).__name__.lower() or type(e).__name__ == "AcceleratorError":
        raise e


def _generate(proc, model, dev, chunk, sr, torch, want_conf=False):
    """Whisper decoding that refuses to loop: stricter settings are tried when the first output repeats itself.
    Returns (text, looped, words); words = [[word, confidence], ...], empty unless want_conf=True."""
    feats = proc(chunk, sampling_rate=sr, return_tensors="pt").input_features.to(dev).to(model.dtype)
    tries = [dict(num_beams=1, no_repeat_ngram_size=6),
             dict(num_beams=3, no_repeat_ngram_size=4, repetition_penalty=1.2),
             # last resort stays greedy: random sampling in half precision can hit NaN/inf probabilities, which crashes the
             # GPU ("device-side assert") and leaves it unusable until the backend restarts
             dict(num_beams=1, no_repeat_ngram_size=3, repetition_penalty=1.5)]
    best, best_w = "", []
    for kw in tries:
        words, out, ids = [], None, None
        with torch.no_grad():
            if want_conf and _CONF_OK[0]:
                try:
                    out = model.generate(feats, task="transcribe", max_new_tokens=220, return_dict_in_generate=True,
                                         output_scores=True, **kw)
                    ids = out.sequences
                except Exception as e:
                    _raise_if_cuda(e)            # a broken GPU must stop the job, not be hidden
                    _CONF_OK[0] = False          # this model cannot give scores: carry on without them
                    out = None
            if out is None:
                try:
                    ids = model.generate(feats, task="transcribe", max_new_tokens=220, **kw)
                except (ValueError, TypeError, KeyError):   # some fine-tuned models have no task tokens
                    ids = model.generate(feats, max_new_tokens=220, **kw)
        text = proc.batch_decode(ids, skip_special_tokens=True)[0].strip()
        if out is not None:
            try:
                words = _piece_words(proc, out, model, torch)
            except Exception as e:
                _raise_if_cuda(e)
                words = []
        t, flags = clean_segment(text)
        if t and "loop" not in flags and compression_ratio(text) < 2.4:
            return t, False, words
        if not best:
            best, best_w = t, words
    return best, True, best_w  # still repetitive after retries: keep one copy of the looped words, but do not trust it for summaries


def _short_error(e, session_id):
    """Message shown on the session: the error, plus the file and line it came from. The full traceback goes to
    storage/errors.log (never into the database, so transcript text cannot leak into the message)."""
    import traceback
    tb = traceback.extract_tb(e.__traceback__)
    where = f" [{Path(tb[-1].filename).name}:{tb[-1].lineno} in {tb[-1].name}]" if tb else ""
    try:
        log = STORAGE_DIR / "errors.log"
        with open(log, "a", encoding="utf-8") as f:
            f.write(f"\n=== {datetime.now():%Y-%m-%d %H:%M:%S} session {session_id} ===\n")
            f.write("".join(traceback.format_exception(type(e), e, e.__traceback__)))
    except Exception:
        pass
    first = (str(e).strip().splitlines() or [type(e).__name__])[0]
    msg = f"{type(e).__name__}: {first}"
    return (msg[:500 - len(where)] + where)[:500]


def _ceb_share(text):
    p = langid.summarize(langid.analyze(text))
    return p["percent"]["ceb"], p["percent"]["eng"]


def pick_text(wh, ce):
    """Hybrid choice for one window. Whisper is better for English and punctuation, the Cebuano model for Bisaya.
    CTC text wins when Whisper found nothing or when the window sounds Bisaya and the CTC text reads more Bisaya.
    CTC text that is gibberish (one long run of letters) never wins: an empty window is better than invented letters."""
    if not ce or looks_gibberish(ce):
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


def _trim_unsure(text, ex):
    """Remove long low-confidence runs (invented text) from the chosen text and its confidence words."""
    if not DROP_UNSURE or not text or not ex.get("words"):
        return text, ex
    from .confidence import drop_unsure_runs
    new, words = drop_unsure_runs(text, ex["words"], UNSURE_BELOW, UNSURE_RUN)
    return new, dict(ex, words=words)


def _extra(text, wh, wh_w, ce, ce_w):
    """Confidence words of the engine whose text was kept, and the other engine's text for the same stretch."""
    if ce and text == ce:
        return {"words": ce_w, "alt": wh if wh != ce else None}
    return {"words": wh_w, "alt": ce if ce and ce != wh else None}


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
    first, second_w = [], {}
    proc, model, dev = _whisper()
    for i, (a, b) in enumerate(pieces):
        _prog(sid, 12 + 40 * i / n, f"Transcribing, pass 1 of 2 ({i + 1}/{n})")
        first.append(_generate(proc, model, dev, y[a:b], sr, torch, want_conf=True))
    free_models()
    second = {}
    todo = [i for i, (wh, loop, _w) in enumerate(first) if _flag_for_cebuano(wh, loop)]
    if todo and not FAKE_AI:
        try:
            cproc = cmodel = cdev = None
            if CEB_ENGINE == "whisper":
                cproc, cmodel, cdev = _whisper(CEB_WHISPER_MODEL)
            for j, i in enumerate(todo):
                _prog(sid, 52 + 28 * j / max(1, len(todo)), f"Reading the Bisaya parts, pass 2 of 2 ({j + 1}/{len(todo)})")
                a, b = pieces[i]
                if CEB_ENGINE == "whisper":
                    g = _generate(cproc, cmodel, cdev, y[a:b], sr, torch, want_conf=True)
                    second[i], second_w[i] = g[0], g[2]
                else:
                    from . import ctc_engine
                    raw, second_w[i] = ctc_engine.transcribe_chunk(y[a:b], sr, CEB_MODEL_DIR, with_conf=True)
                    second[i] = clean_segment(raw)[0]
        except Cancelled:
            raise
        except Exception as e:        # the Cebuano model is optional: keep the first pass if it cannot run
            second = {}
            _prog(sid, 80, "Cebuano model unavailable, using pass 1")
        finally:
            free_models()
    segs, shaky, extra = [], set(), {}
    for i, (a, b) in enumerate(pieces):
        wh, loop, wh_w = first[i]
        ce = second.get(i, "")
        text = pick_text(wh, ce)
        ex = _extra(text, wh, wh_w, ce, second_w.get(i, []))
        was_wh = text == wh
        text, ex = _trim_unsure(text, ex)
        if text:
            if loop and was_wh:
                shaky.add(len(segs))
            extra[len(segs)] = ex
            segs.append((a / sr, b / sr, text))
    return segs, len(y) / sr, shaky, extra


def transcribe(wav_path: str, sid=None):
    """Return (segments, duration, shaky, extra). One segment per speech window (<= 30 s, cut at pauses).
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
        return segs, duration, set(), {}

    import torch
    engine = ASR_ENGINE if ASR_ENGINE in ("whisper", "ceb", "hybrid", "router") else "whisper"
    if engine == "router":
        return _transcribe_router(y, sr, sid)
    proc = model = dev = None
    if engine != "ceb":
        proc, model, dev = _whisper()
    cuts = cut_points(y, sr)
    total = len(cuts) - 1
    segs, shaky, extra = [], set(), {}
    for k in range(total):
        a, b = cuts[k], cuts[k + 1]
        _prog(sid, 15 + 65 * k / total, f"Transcribing part {k + 1} of {total}")
        chunk = y[a:b]
        if float(np.sqrt(np.mean(chunk ** 2))) < 0.003 or speech_ratio(chunk, sr) < 0.06:  # silence or noise only: skip
            continue
        wh, loop, wh_w = "", False, []
        ce, ce_w = "", []
        if engine in ("whisper", "hybrid"):
            wh, loop, wh_w = _generate(proc, model, dev, chunk, sr, torch, want_conf=True)
        if engine in ("ceb", "hybrid"):
            from . import ctc_engine
            raw, ce_w = ctc_engine.transcribe_chunk(chunk, sr, CEB_MODEL_DIR, with_conf=True)
            ce, _ = clean_segment(raw)
        text = pick_text(wh, ce) if engine == "hybrid" else (ce if engine == "ceb" else wh)
        ex = _extra(text, wh, wh_w, ce, ce_w)
        was_wh = text == wh
        text, ex = _trim_unsure(text, ex)
        if text:
            if loop and was_wh:
                shaky.add(len(segs))
            extra[len(segs)] = ex
            segs.append((a / sr, b / sr, text))
    return segs, duration, shaky, extra


def run(session_id: int, clean: str | None = None):
    RUNNING.add(session_id)
    db = SessionLocal()
    turn = False
    try:
        s = db.get(ClassSession, session_id)
        if s is None:
            return
        try:
            _wait_turn(s.id)
            turn = True
            _prog(s.id, 5, "Preparing the audio")
            dst = str(PROCESSED_DIR / f"{s.id}_16k.wav")
            if not s.raw_path:
                raise RuntimeError("The recording has no audio file.")
            convert_to_wav(s.raw_path, dst)
            s.processed_path = dst
            level = clean if clean in ("off", "light", "strong") else CLEAN_AUDIO
            asr_wav = dst
            if level in CLEAN_FILTERS and not FAKE_AI:
                _prog(s.id, 10, "Reducing background noise")
                asr_wav = str(PROCESSED_DIR / f"{s.id}_clean.wav")
                clean_wav(dst, asr_wav, level)
            try:
                segs, duration, shaky, extra = transcribe(asr_wav, s.id)
            finally:
                free_models()
            s.duration_sec = duration
            card_ids = [f.id for f in s.flashcards]
            if card_ids:  # a reprocess replaces the cards, so students' "seen" marks for the old ones go too
                db.query(FlashcardProgress).filter(FlashcardProgress.card_id.in_(card_ids)).delete(synchronize_session=False)
            db.query(FlashcardDeck).filter(FlashcardDeck.session_id == s.id).delete(synchronize_session=False)
            for old in (s.segments + s.summaries + s.keywords + s.flashcards + s.fixes):
                db.delete(old)
            if s.review:
                db.delete(s.review)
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
            rows = []
            for (a, b, t), role, tag in zip(segs, roles, tags):
                row = TranscriptSegment(session_id=s.id, start_time=a, end_time=b,
                                        speaker_role=role, language_tags=tag or None, text=t)
                db.add(row)
                rows.append(row)
            db.flush()
            for i, row in enumerate(rows):          # how sure the engine was about each word (for the Needs review list)
                ex = extra.get(i)
                if ex and (ex["words"] or ex["alt"]):
                    db.add(SegmentConfidence(segment_id=row.id, words_json=json.dumps(ex["words"], ensure_ascii=False), alt_text=ex["alt"]))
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
            if s is not None:
                s.status, s.error = "failed", "Cancelled. Press Retry processing to start again."
        except Exception as e:  # keep the message short and free of transcript text
            msg = _short_error(e, session_id)
            db.rollback()       # after a database error Postgres refuses every command until the transaction is undone;
            s = db.get(ClassSession, session_id)   # without this the session stayed on "processing" forever
            if s is not None:
                s.status, s.error = "failed", msg
                notify(db, [s.teacher_id] + admin_ids(db), "failed", f"“{s.title}” failed to process", f"session:{s.id}")
        db.commit()
    finally:
        if turn:
            _GPU.release()
        PROGRESS.pop(session_id, None)
        RUNNING.discard(session_id)
        CANCELLED.discard(session_id)
        db.close()


def _write_notes(db, s, full, part="all"):
    """part: summary (key sentences, overview, keywords) | cards (flashcards) | all.
    The overview, keywords and cards come from the language model if it is running, otherwise from the rules."""
    n = notes_mod.build(full, progress=lambda i, k: _prog(s.id, 92 + int(6 * i / max(1, k)), f"Writing the notes ({i + 1}/{k})"))
    if part in ("all", "summary"):
        ext = nlp.extractive(full)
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
    turn = False
    try:
        s = db.get(ClassSession, session_id)
        if s is None:
            return
        try:
            _wait_turn(s.id)
            turn = True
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
            if s is not None:
                s.status, s.error = "completed", None      # the old notes are still there
        except Exception as e:
            db.rollback()
            s = db.get(ClassSession, session_id)
            if s is not None:
                s.status, s.error = "completed", "Could not rewrite the notes: " + str(e)[:200]
        db.commit()
    finally:
        if turn:
            _GPU.release()
        PROGRESS.pop(session_id, None)
        RUNNING.discard(session_id)
        CANCELLED.discard(session_id)
        db.close()


def _notify_done(db, s):
    ids = [i for (i,) in db.query(Enrollment.student_id).filter(Enrollment.classroom_id == s.classroom_id)]
    notify(db, [s.teacher_id], "ready", f"“{s.title}” is ready: transcript and summary", f"session:{s.id}")
    notify(db, ids, "lesson", f"New lesson available: {s.title}", f"session:{s.id}")
