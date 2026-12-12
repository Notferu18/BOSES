"""PLACEHOLDER language modules for v1.
These are simple rule-based stand-ins so the whole flow works end to end.
They are replaced later by: BI-LSTM extractive summarizer + SHAP, abstractive model,
YAKE keywords and T5 flashcards."""
import re
from collections import Counter

_STOP = set("""the and for that this with from have will are was were you your our not but they them
what when which about into than then there their can has had its also been more some such these those
ang ng sa mga na kay ni nga kini kana ako ikaw siya kami kita sila atong akong imong among amo karon
ug og ba ra lang pa man gyud usab naa wala dili mao unsa kung kon para ito iyon yung ay at ang""".split())


def sentences(text: str):
    parts = re.split(r"(?<=[.!?])\s+", text.strip())
    return [p.strip() for p in parts if len(p.strip()) > 20]


def extractive(text: str, n: int = 3):
    s = sentences(text)
    if not s:
        return []
    ranked = sorted(range(len(s)), key=lambda i: len(s[i]), reverse=True)[:n]
    return [s[i] for i in sorted(ranked)]


def keywords_placeholder(text: str, n: int = 8):
    words = [w for w in re.findall(r"[A-Za-zÀ-ÿ']{4,}", text.lower()) if w not in _STOP]
    return [(w, float(c)) for w, c in Counter(words).most_common(n)]


def flashcards(text: str, kws, n: int = 3):
    s = sentences(text)
    cards = []
    for kw, _ in kws:
        hit = next((x for x in s if kw in x.lower()), None)
        if hit:
            cards.append((f"What was said about \"{kw}\"?", hit))
        if len(cards) >= n:
            break
    return cards


def keywords(text: str, n: int = 8):
    """YAKE keyword extraction. Returns (list of (keyword, score), is_placeholder).
    YAKE: a LOWER score means a MORE relevant keyword. Falls back to the simple
    counter if yake is not installed."""
    try:
        import yake  # pyright: ignore[reportMissingImports]  (optional dependency)
    except ImportError:
        return keywords_placeholder(text, n), True
    if len(text.split()) < 5:
        return [], False
    ex = yake.KeywordExtractor(lan="en", n=2, dedupLim=0.8, top=n * 3)
    out = []
    for kw, score in ex.extract_keywords(text):
        toks = kw.lower().split()
        if toks[0] in _STOP or toks[-1] in _STOP:  # drop phrases starting/ending with Tagalog/Bisaya function words
            continue
        out.append((kw, float(score)))
        if len(out) >= n:
            break
    return out, False
