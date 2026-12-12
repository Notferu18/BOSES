"""Summary, keywords and flashcards from a class transcript (rule-based, no model download).

The earlier stand-in picked the longest sentences and counted words, so a looping transcript produced
keywords like "isang" and cards like 'What was said about "isang"?'. This version:
  * cleans repeats/garbage first and keeps only sentences that read like real speech
  * ignores function words of English, Filipino and Bisaya plus classroom fillers (okay, next, number, sige ...)
  * weights words by how rare they are in everyday language (wordfreq) so topic words beat common ones
  * writes fill-in-the-blank and definition cards from real sentences, never "What was said about X?"
"""
from typing import Any
import math
import re
from collections import Counter

from . import language_id as langid
from .textclean import clean_segment, collapse_repeats, strip_garbage, words as _words

_STOP_EN = set("""a about above after again all also am an and any are as at be because been before being below between both but by can could
did do does doing down during each few for from further had has have having he her here hers herself him himself his how i if in into is
it its itself just let me more most my myself no nor not now of off on once only or other our ours ourselves out over own same she should
so some such than that the their theirs them themselves then there these they this those through to too under until up very was we were
what when where which while who whom why will with would you your yours yourself yourselves thing things really actually maybe""".split())
_STOP_FIL = set("""ang ng sa mga na at ni kay si ay ito iyon iyan yung yun yan po opo hindi ngayon dahil kasi naman din rin bakit ano saan sino kailan
paano talaga sige mayroon meron may nasa namin natin ninyo inyo amin atin kanila kanya niya nila ako ikaw siya kami kayo tayo sila ko mo
niyo ba pa lang nga pero kung kapag pag mas masyado sobra sana siguro baka puwede pwede dapat kailangan isang isa dalawa tatlo lahat iba
ibang yata raw daw pala tapos pagkatapos bago habang para upang kaya kaysa mula hanggang""".split())
_STOP_CEB = set("""ang sa ug og ni kay nga mga ko ka mo nimo nako niya nila namo nato ninyo atong akong imong among amo kini kana kanang niini adto
dili wala walay naa naay unsa unsay asa ngano kinsa karon gyud lagi ra pud usab mao maoy kaayo kaayu bitaw man ba na pa lang diay nga
ako ikaw siya kami kita kamo sila kining ani ana ato imo iya ayaw bisan murag unya busa aron tungod gikan hangtod samtang basta
kuno unta dayon gihapon usa duha tulo upat lima ra sab pud""".split())
_FILLER = set("""okay ok oh ah uh um hmm yes yeah yep no nope sir maam ma'am class please now next sige number numbers again answer answers
one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty
first second third last good great nice right correct wrong ready done hello hi thank thanks welcome listen look see say said saying
like just well mean know think going gonna want need let lets get got go goes make made take took put sit stand open close
ngay hala hay uy oy ay naman nga lagi sige-sige ayos opo dari tapad dalagan adto kuha kuhaa hatag ihatag hatagi pasa ipasa sulati basaha tan-awa paminaw hunong tindog lingkod sumulat basahin makinig tumayo umupo kunin ulitin""".split())
STOP = _STOP_EN | _STOP_FIL | _STOP_CEB | _FILLER
_NAME = re.compile(r"^[A-Z][a-z]+$")


def _tok(s):
    return [w.lower() for w in _words(s)]


def _rarity(w: str) -> float:
    """4..7: how special a word is. Everyday words ~1, unknown/rare words high. Unknown spellings get a middle value."""
    try:
        z = max(langid._zipf(w, "en"), langid._zipf(w, "fil"))
    except Exception:
        z = 0.0
    if z <= 0:
        return 4.0
    return max(0.5, 7.5 - z)


def _real_word(w: str) -> bool:
    """A word we can vouch for: common or rare real English/Filipino, or a Cebuano root. Mishearings like 'kabanylit' fail."""
    try:
        if max(langid._zipf(w, "en"), langid._zipf(w, "fil")) >= 1.5:
            return True
        return w in langid.roots() or langid._ceb_stem_hit(w) is not None
    except Exception:
        return True


def _known_share(sentence: str) -> float:
    try:
        return langid.summarize(langid.analyze(sentence))["coverage"] / 100
    except Exception:
        return 1.0


def clean_text(text: str) -> str:
    t, _ = collapse_repeats(strip_garbage(text))
    return t


# Classroom talk that is not lesson content: instructions, counting, calling on students, talking TO someone.
_CHATTER = re.compile(r"(?:^|\b)(?:(?:number|no\.|question|item|group)\s*(?:\d+|one|two|three|four|five|six|seven|eight|nine|ten)\b|okay class|good (?:morning|afternoon)|raise your|take out|"
                      r"pass (?:your|the|it)|ipasa|isulat|isusulat|sagota|sumagot|ayaw|palihug|please\b|let'?s|let us|tara na|dali ka|bota|pali ko|"
                      r"mga bata|boys and girls|next slide|one,? two,? three|pangutan-a|pamati|paminaw)\b", re.I)
_IMPERATIVE = set("write read take give look open close listen raise pass answer say tell show put turn copy get bring come stand sit stop wait try "
                  "think isulat basaha tan-awa pamati ipasa sagota sulata kuhaa hatagi".split())
_PERSON = set("i you we me my your our ko mo ka nimo nako ikaw kayo ninyo natin namin tayo kita ta mi".split())


def is_chatter(s: str) -> bool:
    """True for sentences that talk TO the class (instructions, counting, 'you', 'ka/mo') instead of stating something about the lesson."""
    w = _tok(s)
    if not w:
        return True
    if _CHATTER.search(s) or w[0] in _IMPERATIVE:
        return True
    pron = sum(x in _PERSON for x in w)
    return pron >= 2 and pron / len(w) >= 0.2


_NEEDS_CTX = set("this that it its these those they he she there again also then so but and because which who given such".split())


def needs_context(s: str) -> bool:
    """A sentence that only makes sense after the one before it ('This is the sequence...', 'It is considered...')."""
    w = _tok(s)
    return not w or w[0] in _NEEDS_CTX


def is_question(s: str) -> bool:
    return s.rstrip().endswith("?")


def sentences(text: str):
    """Sentences that state something about the lesson: 6-40 words, varied vocabulary, mostly recognisable words, no questions, no classroom talk."""
    out, seen = [], []
    for raw in re.split(r"(?<=[.!?])\s+", clean_text(text)):
        s = re.sub(r"^(?:(?:okay|ok|again|so|now|next|alright|all right|oh|yes|sige|and|but)[,.]?\s+)+", "", raw.strip(" -–—\"'"), flags=re.I)
        s = s[:1].upper() + s[1:]
        w = _tok(s)
        if not 6 <= len(w) <= 40 or is_question(s) or is_chatter(s):   # lesson statements only: no questions, no classroom talk
            continue
        if len(set(w)) / len(w) < 0.6:
            continue
        content = [x for x in w if x not in STOP and len(x) > 2 and not x.isdigit()]
        if len(content) < 2:
            continue
        if _known_share(s) < 0.55:
            continue
        ws = set(w)
        if any(len(ws & o) / len(ws | o) > 0.6 for o in seen):   # same sentence said twice
            continue
        seen.append(ws)
        out.append(s)
    return out


def _weights(text: str):
    """word -> weight over the whole transcript."""
    toks = [x for x in _tok(clean_text(text)) if x not in STOP and len(x) >= 3 and not x.isdigit()]
    c = Counter(toks)
    caps = {w.lower() for w in _words(clean_text(text)) if len(w) >= 3 and w.isupper()}   # PLOT, SWOT ... teacher stressed it
    wt = {}
    for w, n in c.items():
        if not _real_word(w) and not (w in caps and n >= 2):   # misheard words never become keywords
            continue
        v = (1 + math.log(n)) * _rarity(w)
        if w in caps:
            v *= 1.8
        wt[w] = v
    return wt


POOL = 40          # candidate sentences that SHAP ranks


def _pool(text: str, extra=()):
    """Candidate lesson sentences (self-contained statements). `extra` sentences are always included."""
    sents = sentences(text)
    free = [s for s in sents if not needs_context(s)]
    if len(free) >= 3:
        sents = free
    wt = _weights(text)
    sents = sorted(sents, key=lambda s: -sum(wt.get(x, 0) for x in set(_tok(s))) / (len(_tok(s)) ** 0.5))[:POOL]
    for e in extra:
        if e not in sents:
            sents.append(e)
    return sents, wt


SHAP_ENGINE = "none"     # which engine the last shap_values() call used: shap | closed-form | none


def shap_values(text: str, extra=()):
    """SHAP importance of each candidate sentence for the summary.

    The model being explained is a summary-value function f(S) = sum of the weights of the distinct key words covered by the
    chosen sentences S (frequency x rarity; a word said in two chosen sentences counts once, so repeating the same idea earns
    no extra credit). SHAP (Shapley values, via the `shap` library) shares each word's credit fairly among the sentences
    that contain it. Returns (sentences, values, per_word) where per_word[i] = {word: (credit, number of candidate sentences that contain it)}."""
    global SHAP_ENGINE
    import numpy as np
    sents, wt = _pool(text, extra)
    toks = [set(x for x in _tok(s) if x in wt) for s in sents]
    vocab = sorted({w for ts in toks for w in ts})
    if not sents or not vocab:
        SHAP_ENGINE = "none"
        return sents, [0.0] * len(sents), [{} for _ in sents]
    idx = {w: j for j, w in enumerate(vocab)}
    A = np.zeros((len(sents), len(vocab)))
    for i, ts in enumerate(toks):
        for w in ts:
            A[i, idx[w]] = 1.0
    wv = np.array([wt[w] for w in vocab])

    def f(masks):                                   # masks: (m, n_sentences) of 0/1 -> summary value
        return ((np.atleast_2d(masks) @ A) > 0).astype(float) @ wv

    n = len(sents)
    try:
        import shap
        ex = shap.explainers.Permutation(f, np.zeros((1, n)), max_evals=2 * n * 6000 + 1, seed=0)
        res: Any = ex(np.ones((1, n)))           # a shap.Explanation; shap's stubs say list
        vals = np.asarray(res.values[0], dtype=float)
        engine = "shap"
    except Exception:                               # shap not installed: the same Shapley values in closed form
        k = A.sum(axis=0)
        vals = (A * (wv / np.maximum(k, 1))).sum(axis=1)
        engine = "closed-form"
    k = A.sum(axis=0)
    credit = [{vocab[j]: (float(wv[j] / k[j]), int(k[j])) for j in range(len(vocab)) if A[i, j]} for i in range(n)]
    SHAP_ENGINE = engine
    return sents, [float(v) for v in vals], credit


def extractive(text: str, n: int = 4):
    """Key sentences: the sentences with the highest SHAP importance, near-duplicates skipped, shown in speaking order."""
    sents, vals, _ = shap_values(text)
    order = sorted(range(len(sents)), key=lambda i: -vals[i])
    picked = []
    for i in order:
        a = set(_tok(sents[i]))
        if any(len(a & set(_tok(sents[j]))) / max(1, len(a | set(_tok(sents[j])))) > 0.5 for j in picked):
            continue
        picked.append(i)
        if len(picked) >= n:
            break
    pos = {s: text.find(s[:30]) for s in sents}
    return [sents[i] for i in sorted(picked, key=lambda i: pos[sents[i]])]


def keywords(text: str, n: int = 8):
    """Returns ([(keyword, score)], is_placeholder). Highest score first. Single words plus repeated two-word terms."""
    wt = _weights(text)
    if not wt:
        return [], False
    toks = _tok(clean_text(text))
    cnt = Counter(toks)
    caps = {w.lower() for w in _words(clean_text(text)) if len(w) >= 3 and w.isupper()}
    need = 2 if len(toks) >= 300 else 1          # a word said once in a long lesson is rarely a topic
    wt = {w: v for w, v in wt.items() if cnt[w] >= need or w in caps}
    if not wt:
        return [], False
    pair = Counter(zip(toks, toks[1:]))
    cand = dict(wt)
    for (a, b), k in pair.items():
        if k >= (3 if len(toks) >= 300 else 2) and a in wt and b in wt:
            cand[f"{a} {b}"] = (wt[a] + wt[b]) * 0.7 * k / 2 + 1
    best, used = [], set()
    for kw, sc in sorted(cand.items(), key=lambda x: -x[1]):
        parts = kw.split()
        if any(p in used for p in parts):   # "plot structure" replaces "plot" and "structure"
            continue
        best.append((kw, round(float(sc), 2)))
        used.update(parts)
        if len(best) >= n:
            break
    return best, False


_PRON = {"this", "that", "it", "these", "those", "there", "he", "she", "they", "we", "you", "i", "who", "what", "which",
         "ito", "iyon", "siya", "sila", "kini", "kana", "ana", "ini"}
_DEF = re.compile(r"^(?P<term>[A-Za-z][\w'’\- ]{1,40}?)\s+(?:is|are|means|refers to|ay|kay|mao ang|kahulugan sa)\s+(?:the |a |an |ang )?(?P<d>.{12,})$", re.I)


def _blank(sentence: str, term: str) -> str:
    return re.sub(re.escape(term), "_____", sentence, count=1, flags=re.I)


def flashcards(text: str, kws, n: int = 6):
    """Definition cards ('What is X?') when a sentence defines a keyword, otherwise fill-in-the-blank cards."""
    sents = sentences(text)
    if not sents:
        return []
    kw_single = [k for k, _ in kws if " " not in k] or [k for k, _ in kws]
    wt = _weights(text)
    cards, used_sent, used_kw = [], set(), set()
    for i, s in enumerate(sents):          # 1) definitions
        m = _DEF.match(s.rstrip(".!? "))
        if not m:
            continue
        term = m.group("term").strip()
        tl = term.lower()
        if tl in _PRON or tl.split()[0] in _PRON or len(term.split()) > 4:
            continue
        if not any(k in tl for k in kw_single):
            continue
        shown = re.sub(r"^(The|A|An)\s", lambda m: m.group(1).lower() + " ", term)
        cards.append((f"What is {shown}?", s))
        used_sent.add(i)
        used_kw.update(k for k in kw_single if k in tl)
    ranked = sorted(range(len(sents)), key=lambda i: -sum(wt.get(x, 0) for x in set(_tok(sents[i]))))
    for i in ranked:                        # 2) fill in the blank
        if len(cards) >= n:
            break
        if i in used_sent:
            continue
        s = sents[i]
        if needs_context(s) or not 8 <= len(_tok(s)) <= 24 or _known_share(s) < 0.85:
            continue                          # fragments, 'This is...' lines and garbled speech make bad cards
        here = [k for k in kw_single if k not in used_kw and re.search(r"\b" + re.escape(k) + r"\b", s, re.I)]
        if not here:
            continue
        k = max(here, key=lambda x: wt.get(x, 0))
        shown = re.search(r"\b" + re.escape(k) + r"\b", s, re.I).group(0)
        cards.append((f"Fill in the blank: {_blank(s, shown)}", f"{shown}"))
        used_sent.add(i)
        used_kw.add(k)
    return cards[:n]
