"""Word confidence and suggestions for the 'Needs review' step.

The speech engines already know how sure they were about every word. We keep that number, mark the unsure words, and
offer a few possible replacements. A teacher decides every change: nothing here edits the transcript by itself."""
import difflib
import json
import math
import re

LETTERS = re.compile(r"[A-Za-zñÑ]+(?:['\-][A-Za-zñÑ]+)*")


def norm(w: str) -> str:
    return re.sub(r"[^a-zñ]", "", (w or "").lower())


def _word(s: str) -> str:
    m = LETTERS.findall(s)
    return "".join(m) if len(m) == 1 else (m[0] if m else "")


def words_from_tokens(pieces, logprobs):
    """Whisper: text pieces (a piece that starts with a space begins a new word) and the log-probability of each piece.
    A word's confidence is exp(mean log-prob of its pieces), so one shaky piece lowers it. -> [[word, confidence], ...]"""
    out, cur, lp = [], "", []

    def flush():
        w = _word(cur)
        if w and lp:
            out.append([w, round(math.exp(sum(lp) / len(lp)), 3)])
    for piece, l in zip(pieces, logprobs):
        if not piece:
            continue
        if piece[:1].isspace() and cur.strip():
            flush()
            cur, lp = "", []
        cur += piece
        lp.append(float(l))
    if cur.strip():
        flush()
    return out


def words_from_ctc(ids, probs, id2tok, pad_id, delimiter="|"):
    """Cebuano CTC model: the best letter at each audio frame and its probability. Every spoken letter is a separate
    decision, so a word is only as sure as its weakest letter. -> [[word, confidence], ...]"""
    out, letters, best, prev = [], [], [], None

    def flush():
        w = "".join(letters)
        if w and best:
            out.append([w, round(min(best), 3)])
    for i, p in zip(ids, probs):
        if i == prev:
            if i != pad_id and best:
                best[-1] = max(best[-1], float(p))     # same letter held over several frames: keep its strongest frame
            continue
        prev = i
        if i == pad_id:
            continue
        tok = id2tok.get(i, "")
        if tok == delimiter:
            flush()
            letters, best = [], []
        elif tok.isdigit() or tok.startswith("<"):
            continue                                    # accent marker or special token
        else:
            letters.append(tok)
            best.append(float(p))
    flush()
    return [[_word(w) or w, c] for w, c in out if _word(w) or w]


def low_words(words, text, resolved=(), below=0.85):
    """Words under `below` that still appear in the current text and were not checked yet."""
    present = {norm(w) for w in LETTERS.findall(text or "")}
    done = set(resolved)
    seen, out = set(), []
    for w, c in words:
        n = norm(w)
        if c < below and n and n in present and n not in done and n not in seen:
            seen.add(n)
            out.append([w, c])
    return out


def _alt_options(word, text, alt):
    """What the other engine heard where this engine was unsure."""
    a = [x for x in LETTERS.findall(text or "")]
    b = [x for x in LETTERS.findall(alt or "")]
    out = []
    sm = difflib.SequenceMatcher(None, [norm(x) for x in a], [norm(x) for x in b], autojunk=False)
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "replace" and any(norm(x) == norm(word) for x in a[i1:i2]) and j2 - j1 <= 2:
            out.append(" ".join(b[j1:j2]).lower())
    return out


def suggest(word, text, alt, vocab_counts, roots, n=5):
    """Possible replacements, each with where it came from. vocab_counts: how often each word appears in the whole lesson."""
    w = norm(word)
    seen, out = {w}, []

    def add(x, src):
        k = norm(x)
        if k and k not in seen and len(out) < n:
            seen.add(k)
            out.append({"text": x, "source": src})
    for x in _alt_options(word, text, alt):
        add(x, "heard by the other engine")
    pool = [k for k, v in vocab_counts.items() if v >= 2 and len(k) > 2]
    for x in difflib.get_close_matches(w, pool, n=3, cutoff=0.72):
        add(x, "said elsewhere in this lesson")
    for x in difflib.get_close_matches(w, roots or [], n=3, cutoff=0.8):
        add(x, "Cebuano dictionary")
    return out


def ai_options(word, before, line, after, hints, llm_mod):
    """Ask the local language model what fits the surrounding sentences. It only suggests; the answer is cleaned up."""
    prompt = ("A speech recognizer wrote this classroom sentence (Bisaya / Tagalog / English mixed). The word \"" + word + "\" "
              "might be wrong. Use the sentences before and after to decide which word was probably said. "
              "Give at most 3 single replacement words, best first, or an empty list if the word looks right or you are not sure. "
              'Reply with JSON only: {"options":["word1","word2"]}\n\n'
              "Before: " + (before or "-") + "\nSentence: " + line + "\nAfter: " + (after or "-") + "\n"
              + ("Possible words: " + ", ".join(hints) if hints else ""))
    raw = llm_mod.generate(prompt, "You help a teacher fix speech-recognition mistakes. Never invent words you are unsure of.", max_tokens=120)
    try:
        opts = json.loads(raw).get("options", [])
    except Exception:
        return []
    clean, seen = [], {norm(word)}
    for o in opts if isinstance(opts, list) else []:
        o = str(o).strip().lower()
        if LETTERS.fullmatch(o) and len(o) <= 25 and norm(o) not in seen:
            seen.add(norm(o))
            clean.append(o)
    return clean[:3]
