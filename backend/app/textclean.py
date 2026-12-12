"""Cleaning for speech-to-text output: Whisper sometimes loops ("Diyeloog. Diyeloog. Diyeloog. ...") or writes symbols
from other scripts when it hears noise or a language it does not know. Everything here is rule-based and cheap."""
import re
import zlib

# letters/punctuation we expect in Bisaya / Filipino / English classroom speech
_OK_CHAR = re.compile(r"[^\w\s.,!?;:'’\"“”()\-–—%/&+$#@*…°]|[^\x00-ɏ‐-‧€]", re.UNICODE)
_WORD = re.compile(r"[A-Za-zÀ-ɏÑñ0-9]+(?:['’\-][A-Za-zÀ-ɏÑñ0-9]+)*")
_HALLU = ("thank you for watching", "thanks for watching", "please subscribe", "subscribe to", "subtitles by",
          "amara.org", "like and subscribe", "see you in the next video", "transcribed by")


def strip_garbage(text: str) -> str:
    """Drop characters from other scripts (Khmer, Thai, Arabic...), box/circle symbols and long runs of symbols."""
    t = _OK_CHAR.sub(" ", text)
    t = re.sub(r"([^\w\s])\1{2,}", r"\1", t)          # ..... !!!!! -----
    return re.sub(r"\s+", " ", t).strip()


def collapse_repeats(text: str, max_keep: int = 1):
    """Collapse a word or phrase that repeats back to back (3+ times) into a single copy.
    Returns (clean_text, looped) where looped says a loop was found."""
    toks = text.split()
    if len(toks) < 4:
        return text, False
    key = [re.sub(r"[^\w'’\-]", "", t.lower()) for t in toks]
    out_i, looped, i, n = [], False, 0, len(toks)
    while i < n:
        hit = False
        for size in range(1, 9):                       # phrase length 1..8 words
            if i + size * 3 > n:
                break
            unit = key[i:i + size]
            if not any(unit):
                continue
            reps = 1
            while i + (reps + 1) * size <= n and key[i + reps * size:i + (reps + 1) * size] == unit:
                reps += 1
            if reps >= 3:                               # a legitimate "ha ha" (2x) stays, 3+ is a loop
                out_i.extend(range(i, i + size * max_keep))
                i += size * reps
                looped = hit = True
                break
        if not hit:
            out_i.append(i)
            i += 1
    return " ".join(toks[j] for j in out_i), looped


def compression_ratio(text: str) -> float:
    b = text.encode("utf-8")
    return len(b) / max(1, len(zlib.compress(b))) if b else 0.0


def is_hallucination(text: str) -> bool:
    t = text.lower()
    return any(h in t for h in _HALLU)


def drop_hallucinated_sentences(text: str) -> str:
    """Remove only the sentences that contain a known Whisper filler ("thanks for watching"...), keep the real speech."""
    parts = re.split(r"(?<=[.!?])\s+", text)
    return " ".join(p for p in parts if not is_hallucination(p)).strip()


def words(text: str):
    return _WORD.findall(text)


def clean_segment(text: str):
    """Full cleanup for one transcript window. Returns (text, flags) where text is '' if nothing trustworthy is left."""
    flags = set()
    t = strip_garbage(text)
    if t != text.strip():
        flags.add("garbage")
    t, looped = collapse_repeats(t)
    if looped:
        flags.add("loop")
    if is_hallucination(t):
        flags.add("hallucination")
        t = drop_hallucinated_sentences(t)
    w = words(t)
    if not w:
        return "", flags
    if len(w) >= 8 and len(set(x.lower() for x in w)) / len(w) < 0.3:   # almost the same few words over and over
        flags.add("repetitive")
        return "", flags
    return t, flags


def looks_gibberish(text: str) -> bool:
    """A character-level model (the Cebuano CTC model) sometimes outputs one long run of letters with no spaces
    ("Abediniadidaouerdolodloilioia...") when it cannot follow the audio. Such a 'word' is long and full of vowel runs
    (aoue, oooio); real long words (characterization, mag-compile) are not. Gibberish if those words hold most letters."""
    w = [x.replace("-", "") for x in re.findall(r"[A-Za-zÀ-ɏÑñ'’\-]+", text)]
    total = sum(len(x) for x in w)
    if not total:
        return False
    bad = sum(len(x) for x in w if len(x) >= 25 or (len(x) >= 12 and re.search(r"[aeiou]{3}", x.lower())))
    return bad / total >= 0.5
