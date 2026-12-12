"""Overview, keywords and flashcards for a class.

Order of work:
  1. If a local language model (Ollama) is running, ask it for an overview, keywords and flashcards.
  2. Check every answer against the transcript. A keyword, card answer or overview line that is not backed by words
     actually spoken (allowing small spelling differences) is thrown away, so the model cannot invent content.
  3. Anything missing is filled in by the rule-based code in nlp.py. Without Ollama everything comes from nlp.py.
"""
import difflib
import json
import re
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from . import llm, nlp
from .textclean import is_hallucination

SYSTEM = (
    "You help teachers. You get a transcript of a classroom recording made by speech recognition. "
    "The transcript has mistakes, especially Bisaya (Cebuano) and Filipino words, and some words are garbled. "
    "Rules: use only what the transcript says. Ignore garbled or meaningless words. Never invent names, facts or numbers. "
    "Write in English but keep key terms as the teacher said them. Reply with JSON only."
)
SCHEMA = (
    'Return JSON: {"overview": ["3 to 5 short sentences on what the lesson covered"], '
    '"keywords": ["up to 8 key terms of the lesson, 1 to 3 words each, copied from the transcript"], '
    '"flashcards": [{"q": "question", "a": "short answer (max 12 words)"}]} '
    "Flashcards (up to 6): each q is a full question ending in a question mark, for example 'What is the plot of a story?' with the answer 'The sequence of events'. "
    "Only about concepts, terms, definitions and examples that the teacher EXPLAINED. "
    "The answer must be stated in the transcript. Never make a card from the conversation itself: who said what, instructions, "
    "or questions the teacher asked the students. If a question is not answered in the transcript, do not make a card. "
    "Skip anything you are not sure about."
)
CHUNK_WORDS = 1500


@dataclass
class Notes:
    overview: list = field(default_factory=list)
    keywords: list = field(default_factory=list)     # [(term, score)]
    cards: list = field(default_factory=list)        # [(question, answer)]
    key_sentences: list = field(default_factory=list)
    llm_used: bool = False
    message: str = ""                                # why the overview is missing, when it is


# ---------- grounding ----------
class Vocab:
    def __init__(self, text):
        self.words = sorted(set(nlp._tok(text)))
        self.set = set(self.words)
        self._cache = {}

    def has(self, w):
        if w in self.set:
            return True
        if w not in self._cache:
            self._cache[w] = bool(len(w) >= 4 and difflib.get_close_matches(w, self.words, n=1, cutoff=0.78))
        return self._cache[w]

    def share(self, phrase, need_content=1):
        """Share of the phrase's content words that were really spoken. (share, number of content words)"""
        c = [w for w in nlp._tok(phrase) if w not in nlp.STOP and len(w) >= 3 and not w.isdigit()]
        if len(c) < need_content:
            return 0.0, len(c)
        return sum(self.has(w) for w in c) / len(c), len(c)


def _loads(raw):
    try:
        d = json.loads(raw)
        return d if isinstance(d, dict) else {}
    except Exception:
        m = re.search(r"\{.*\}", raw or "", re.S)
        try:
            return json.loads(m.group(0)) if m else {}
        except Exception:
            return {}


def _lines(x):
    if isinstance(x, str):
        x = [p for p in re.split(r"\n+", x) if p.strip()]
    out = []
    for i in x if isinstance(x, list) else []:
        s = re.sub(r"^[\-\*\u2022\d\.\)\s]+", "", str(i)).strip()
        if len(s) > 200:                                  # the model wrote a paragraph: split it into sentences
            out += [p.strip() for p in re.split(r"(?<=[.!?])\s+(?=[A-Z\"\u2018\u201c])", s) if p.strip()]
        elif s:
            out.append(s)
    return out


def _check_overview(lines, vocab):
    keep = []
    for s in lines:
        if not 15 <= len(s) <= 400:
            continue
        sh, n = vocab.share(s, need_content=2)
        if n and sh >= 0.35:
            keep.append(s if re.search(r"[.!?][\"\u201d\u2019']?$", s) else s + ".")
    return keep[:6]


def _check_keywords(items, vocab, text):
    out, seen = [], set()
    low = text.lower()
    for k in _lines(items):
        k = k.strip(" .,:;\"'")
        toks = nlp._tok(k)
        if not 1 <= len(toks) <= 3 or len(k) > 40 or k.lower() in seen:
            continue
        content = [w for w in toks if w not in nlp.STOP and len(w) >= 3 and not w.isdigit()]
        if not content:
            continue
        sh, _ = vocab.share(k)
        if sh < 1.0:                                    # every content word must have been spoken
            continue
        seen.add(k.lower())
        out.append((k, low.count(k.lower())))
    return out


def _norm(s):
    return re.sub(r"[^a-z0-9' ]+", " ", s.lower()).strip()


def _split(text):
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if s.strip()]


def _has(w, toks):
    return w in toks or (len(w) >= 4 and bool(difflib.get_close_matches(w, toks, n=1, cutoff=0.8)))


def _content(s):
    return [w for w in nlp._tok(s) if w not in nlp.STOP and len(w) >= 3 and not w.isdigit()]


def support(q, a, sents):
    """The transcript sentence (or two in a row) that answers the card: it holds the answer's words and is about the
    question's topic, and it is a statement about the lesson, not a question or classroom talk. None = unanswerable."""
    ans = _content(a)
    ques = [w for w in _content(q) if w not in ans]
    if not ans:
        return None
    for i, s in enumerate(sents):
        for cand in (s, s + " " + sents[i + 1] if i + 1 < len(sents) else None):
            if not cand or nlp.is_question(s) or nlp.is_chatter(s):
                continue
            toks = list(set(nlp._tok(cand)))
            if sum(_has(w, toks) for w in ans) / len(ans) < 0.75:
                continue
            if ques and not any(_has(w, toks) for w in ques):
                continue
            return cand
    return None


def _check_cards(items, sents):
    out, seen = [], set()
    for c in items if isinstance(items, list) else []:
        if not isinstance(c, dict):
            continue
        q, a = str(c.get("q", "")).strip(), str(c.get("a", "")).strip()
        if q and not q.endswith("?"):                  # the model gave just a term or a statement: make it a question
            q = ("What is " + q.rstrip(" .:") + "?") if len(q.split()) <= 5 else q.rstrip(" .:") + "?"
        if not (15 <= len(q) <= 220 and q.endswith("?") and 1 <= len(a) <= 120 and len(a.split()) <= 18):
            continue
        if q.lower() in seen or a.lower() in q.lower() or re.search(r"\b(teacher|student|asked|said|told|number \d)\b", q, re.I):
            continue
        if support(q, a, sents) is None:               # nothing in the class answers it
            continue
        seen.add(q.lower())
        out.append((q, a))
    return out


def _check_key_sentences(items, sents):
    """The model may only choose sentences that really are in the transcript; the transcript's own wording is kept."""
    norm = [_norm(s) for s in sents]
    out, used = [], set()
    for x in _lines(items):
        m = difflib.get_close_matches(_norm(x), norm, n=1, cutoff=0.85)
        if not m:
            continue
        i = norm.index(m[0])
        s = sents[i]
        if i in used or nlp.is_question(s) or nlp.is_chatter(s) or nlp.needs_context(s) or not 6 <= len(s.split()) <= 45:
            continue
        used.add(i)
        out.append((i, s))
    return [s for _, s in sorted(out)][:5]


# ---------- model calls ----------
def _chunks(text):
    sents = re.split(r"(?<=[.!?])\s+", text)
    out, cur, n = [], [], 0
    for s in sents:
        w = len(s.split())
        if cur and n + w > CHUNK_WORDS:
            out.append(" ".join(cur))
            cur, n = [], 0
        cur.append(s)
        n += w
    if cur:
        out.append(" ".join(cur))
    return out


def _dump(raw):
    """Keep the model's last raw answer in backend/storage/llm_last.txt so a bad result can be inspected."""
    try:
        d = Path(__file__).resolve().parent.parent / "storage"
        d.mkdir(exist_ok=True)
        (d / "llm_last.txt").write_text(raw or "", encoding="utf-8")
    except Exception:
        pass


def _ask(chunk):
    raw = llm.generate(f"{SCHEMA}\n\nTRANSCRIPT:\n{chunk}", SYSTEM)
    _dump(raw)
    return _loads(raw)


def _reduce(bullets):
    raw = llm.generate("Combine these notes about one class into 4 to 6 short sentences. Use only these notes. "
                       'Return JSON: {"overview": ["..."]}\n\n' + "\n".join("- " + b for b in bullets), SYSTEM, max_tokens=500)
    return _lines(_loads(raw).get("overview"))


def build(text: str, progress=None, n_keywords=8, n_cards=6) -> Notes:
    """text = the cleaned transcript. progress(i, n) is called before each model call."""
    text = nlp.clean_text(text)
    notes = Notes()
    vocab = Vocab(text)
    sents = _split(text)
    ks = []
    ready, why = llm.status()
    over, kws, cards = [], [], []
    got_over = 0
    if ready and len(text.split()) >= 40:
        try:
            parts = _chunks(text)
            raw_over = []
            for i, part in enumerate(parts):
                if progress:
                    progress(i, len(parts))
                d = _ask(part)
                raw_over += _lines(d.get("overview"))
                kws += _check_keywords(d.get("keywords"), vocab, text)
                cards += _check_cards(d.get("flashcards"), sents)
            if len(parts) > 1 and len(raw_over) > 6:
                raw_over = _reduce(raw_over) or raw_over[:6]
            got_over = len(raw_over)
            over = _check_overview(raw_over, vocab)
            notes.llm_used = bool(over or kws or cards)
        except llm.LLMError as e:
            why = "The language model did not answer (" + str(e)[:80] + ")."
    notes.key_sentences = list(dict.fromkeys(ks))[:5]
    notes.overview = over[:6]
    if not notes.overview:
        if not ready:
            notes.message = why
        elif not got_over:
            notes.message = "The language model returned no overview. Try a bigger model or check backend\\storage\\llm_last.txt."
        else:
            notes.message = "The language model's overview did not match the transcript, so it was dropped."
    # keywords: model first (most frequent first), then rules only if the model gave too few
    seen, merged = set(), []
    for k, c in sorted(kws, key=lambda x: -x[1]):
        if k.lower() not in seen:
            seen.add(k.lower())
            merged.append(k)
    if len(merged) < 4:
        for k, _ in nlp.keywords(text, n_keywords)[0]:
            if k.lower() not in seen and len(merged) < n_keywords:
                seen.add(k.lower())
                merged.append(k)
    merged = merged[:n_keywords]
    notes.keywords = [(k, float(len(merged) - i)) for i, k in enumerate(merged)]
    # flashcards: model first, rule-based fill-ins after
    qs = set()
    out = []
    for q, a in cards:
        if q.lower() not in qs:
            qs.add(q.lower())
            out.append((q, a))
    if len(out) < n_cards:
        for q, a in nlp.flashcards(text, notes.keywords, n_cards):
            if q.lower() not in qs and len(out) < n_cards:
                qs.add(q.lower())
                out.append((q, a))
    notes.cards = out[:n_cards] if notes.llm_used else out[:n_cards]
    return notes


def usable_text(segment_texts):
    """Join transcript segments, leaving out hallucinated ones."""
    return " ".join(t for t in segment_texts if t and not is_hallucination(t))
