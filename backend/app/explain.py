"""Explainable notes: why each keyword, key sentence and flashcard was picked. Computed on the fly from the transcript, nothing stored."""
import difflib
import re

from . import nlp
from .spelling import apply_fixes


def _mmss(t):
    t = int(t or 0)
    return f"{t // 60}:{t % 60:02d}"


def _find(segs, needle_tokens):
    """Segments (in time order) whose text contains every token."""
    out = []
    for g in segs:
        toks = set(nlp._tok(g["text"]))
        if all(w in toks for w in needle_tokens):
            out.append(g)
    return out


def _where(segs, sentence):
    """Timestamp of the segment that best matches a sentence."""
    best, score = None, 0.0
    n = re.sub(r"[^a-z0-9 ]+", " ", sentence.lower()).split()
    for g in segs:
        m = difflib.SequenceMatcher(None, n, re.sub(r"[^a-z0-9 ]+", " ", g["text"].lower()).split()).ratio()
        if m > score:
            best, score = g, m
    return _mmss(best["start"]) if best and score > 0.3 else None


def build(segments, fixes, keywords, key_sentences, cards):
    segs = [{"start": s.start_time, "text": apply_fixes(s.text, fixes)} for s in segments]
    full = " ".join(s["text"] for s in segs)
    toks = nlp._tok(nlp.clean_text(full))
    total = max(1, len(toks))
    wt = nlp._weights(full)
    top = sorted(wt.values(), reverse=True)
    out = {"keywords": [], "sentences": [], "cards": [], "note": (
        "Keywords are scored by how often a word is said x how special it is (everyday words score low). "
        "Because the score is a plain sum, each word's share is exact. Key sentences and flashcards must be real, "
        "lesson-stating sentences of the transcript (no questions, no classroom talk).")}
    kws = [k.keyword for k in keywords]
    for k in kws:
        parts = nlp._tok(k)
        hits = _find(segs, parts)
        count = sum(1 for i in range(len(toks) - len(parts) + 1) if toks[i:i + len(parts)] == parts)
        w = sum(wt.get(p, 0) for p in parts) / max(1, len(parts))
        rare = sum(nlp._rarity(p) for p in parts) / len(parts)
        why = []
        if count:
            why.append(f"said {count}x")
        if hits:
            why.append(f"in {len(hits)} part{'s' if len(hits) != 1 else ''} of the class, first at {_mmss(hits[0]['start'])}")
        why.append("a specific term, not an everyday word" if rare >= 4 else ("a fairly common word, kept because the teacher repeated it" if count >= 2 else "a fairly common word, kept as a topic of the lesson"))
        if k.isupper() or any(p.upper() == p and len(p) >= 3 for p in k.split()):
            why.append("said in capitals (stressed)")
        rank = (sum(1 for v in top if v > w) + 1) if w else None
        out["keywords"].append({"keyword": k, "times": count, "parts": len(hits), "first": _mmss(hits[0]["start"]) if hits else None,
                                "rarity": round(rare, 1), "weight": round(w, 1), "rank": rank, "why": "; ".join(why)})
    for s in key_sentences:
        words = set(nlp._tok(s))
        have = [k for k in kws if all(p in words for p in nlp._tok(k))]
        why = "states lesson content"
        if have:
            why += "; contains " + ", ".join(have[:4])
        out["sentences"].append({"text": s, "at": _where(segs, s), "keywords": have, "why": why})
    sents = [x.strip() for x in re.split(r"(?<=[.!?])\s+", full) if x.strip()]
    for c in cards:
        support = None
        ans = set(nlp._tok(c.answer))
        qs = {w for w in nlp._tok(c.question) if w not in nlp.STOP and w not in ans}
        for i, x in enumerate(sents):
            if nlp.is_question(x) or nlp.is_chatter(x):
                continue
            tk = set(nlp._tok(x))
            if ans and len(ans & tk) / len(ans) >= 0.75 and (not qs or qs & tk):
                support = x
                break
        out["cards"].append({"question": c.question, "answer": c.answer, "source": support,
                             "at": _where(segs, support) if support else None,
                             "why": "answer is stated in the transcript" if support else "answer is not clearly stated in one sentence; review before using"})
    return out
