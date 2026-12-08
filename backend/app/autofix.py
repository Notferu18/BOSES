"""Automatic Bisaya spelling fixes. No word-by-word reviewing by the teacher.

  1. spelling.check_text finds words with no Cebuano root and lists close dictionary words as candidates.
  2. English/Filipino words and names are left alone.
  3. With the local language model (Ollama) running, it picks the right candidate from the sentence, or KEEP.
     Without it, only a single very close candidate is accepted.
  4. A fix is stored as an accepted WordFix. The teacher can undo any of them. Nothing is ever invented:
     the replacement must be a word from the Cebuano dictionary.
"""
import difflib
import json
import re

from . import language_id as langid
from . import llm, spelling
from .models import WordFix

WORD = re.compile(r"[A-Za-zñÑ]+")
BATCH = 25


def _ratio(a, b):
    return difflib.SequenceMatcher(None, a, b).ratio()


def _is_name(word, text):
    """Capitalised in the middle of a sentence = probably a person or place."""
    for m in re.finditer(r"(?<![A-Za-zñÑ])" + re.escape(word) + r"(?![A-Za-zñÑ])", text, re.I):
        if m.group(0)[:1].isupper() and not re.search(r"(?:^|[.!?]\s+)$", text[:m.start()]):
            return True
    return False


def _known_other_language(word):
    try:
        return max(langid._zipf(word, "en"), langid._zipf(word, "fil")) >= 1.5
    except Exception:
        return False


def _context(word, texts, width=14):
    pat = re.compile(r"(?<![A-Za-zñÑ])" + re.escape(word) + r"(?![A-Za-zñÑ])", re.I)
    for t in texts:
        m = pat.search(t)
        if m:
            before, after = t[:m.start()].split(), t[m.end():].split()
            return " ".join(before[-width:] + [m.group(0)] + after[:width])
    return word


def _rule_pick(word, cands):
    sc = sorted(((_ratio(word, c), c) for c in cands), reverse=True)
    if not sc:
        return None
    if sc[0][0] >= 0.9 and (len(sc) == 1 or sc[0][0] - sc[1][0] >= 0.06):
        return sc[0][1]
    return None


def _llm_picks(items):
    """items: [(word, context, [candidates])] -> {index: pick or None}. The model may only choose from the candidates."""
    out = {}
    for s in range(0, len(items), BATCH):
        chunk = items[s:s + BATCH]
        payload = [{"id": i, "word": w, "sentence": ctx, "options": c} for i, (w, ctx, c) in enumerate(chunk)]
        prompt = ("Words from a Bisaya / Tagalog / English classroom transcript made by speech recognition. Each word may be misspelled. "
                  "For each item pick the option that is the correct spelling in that sentence, or KEEP if the word is already fine, "
                  "is a name or foreign word, or you are not sure. Prefer KEEP when unsure. "
                  'Return JSON: {"answers":[{"id":0,"pick":"option or KEEP"}]}\n\n' + json.dumps(payload, ensure_ascii=False))
        try:
            raw = llm.generate(prompt, "You check spelling. Reply with JSON only.", max_tokens=1200)
            ans = json.loads(raw).get("answers", [])
        except Exception:
            continue
        for a in ans if isinstance(ans, list) else []:
            try:
                i, pick = int(a["id"]), str(a["pick"]).strip().lower()
            except Exception:
                continue
            if 0 <= i < len(chunk):
                opts = {c.lower(): c for c in chunk[i][2]}
                out[s + i] = opts.get(pick)          # anything not in the options (incl. KEEP) -> None
    return out


def run(db, session_id: int, texts) -> dict:
    """Check the transcript and store accepted fixes. Returns {"checked": n, "fixed": n, "ai": bool}."""
    found = spelling.check_text(" ".join(texts))
    full = " ".join(texts)
    have = {f.word for f in db.query(WordFix).filter(WordFix.session_id == session_id)}
    todo = []
    for word, sugg in found:
        if word in have or not sugg or _known_other_language(word) or _is_name(word, full):
            continue
        todo.append((word, sugg))
    ready = llm.status()[0] and bool(todo)
    picks = {}
    if ready:
        picks = _llm_picks([(w, _context(w, texts), s) for w, s in todo])
    fixed = 0
    for i, (word, sugg) in enumerate(todo):
        pick = picks.get(i) if ready else _rule_pick(word, sugg)
        if pick and pick.lower() != word:
            db.add(WordFix(session_id=session_id, word=word, suggestions=",".join(sugg), status="accepted", replacement=pick))
            fixed += 1
    db.flush()
    return {"checked": len(found), "fixed": fixed, "ai": ready}
