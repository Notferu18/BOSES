"""Explainable summary: SHAP importance of every key sentence, why it was picked, and a popup for every key term
(definition from the lesson + every time it was said). Computed on the fly from the transcript, nothing is stored."""
import re

from . import nlp
from .spelling import apply_fixes


def _terms(full, segs, keywords):
    sents = [s for s in nlp.sentences(full) if not nlp.needs_context(s)]
    out = {}
    for kw in keywords:
        parts = nlp._tok(kw)
        if not parts:
            continue
        secs = []
        for g in segs:
            if all(p in set(nlp._tok(g["text"])) for p in parts):
                secs.append(int(g["start"]))
        cands = [s for s in sents if all(p in set(nlp._tok(s)) for p in parts) and 6 <= len(s.split()) <= 32]
        best = None
        for s in cands:                      # a sentence that defines it ("X is ...") beats any other
            m = nlp._DEF.match(s.rstrip(".!? "))
            if m and any(p in m.group("term").lower() for p in parts):
                best = s
                break
        if best is None and cands:
            best = min(cands, key=lambda s: abs(len(s.split()) - 14))
        out[kw] = {"definition": best, "secs": sorted(set(secs))[:8]}
    return out


_CACHE = {}


def build(segments, fixes, keywords, key_lines):
    segs = [{"start": s.start_time, "text": apply_fixes(s.text, fixes)} for s in segments]
    full = " ".join(g["text"] for g in segs)
    clean = nlp.clean_text(full)
    ck = hash((clean, tuple(key_lines), tuple(k.keyword for k in keywords)))
    if ck in _CACHE:
        return _CACHE[ck]
    sents, vals, credit = nlp.shap_values(clean, extra=[x for x in key_lines if x.strip()])
    top = max(vals) if vals and max(vals) > 0 else 1.0
    order = sorted(range(len(sents)), key=lambda i: -vals[i])
    rank = {i: r + 1 for r, i in enumerate(order)}
    out = []
    for line in key_lines:
        if line not in sents:
            continue
        i = sents.index(line)
        cr = credit[i]
        tot = sum(c for c, _ in cr.values()) or 1.0
        words = sorted(({"word": w, "share": round(100 * c / tot), "only": k == 1} for w, (c, k) in cr.items()), key=lambda x: -x["share"])[:4]
        why = f"Ranked #{rank[i]} of {len(sents)} candidate sentences ({round(100 * vals[i] / top)}% of the top score). "
        lead = [w for w in words if w["share"] >= 8][:3]
        if lead:
            why += "Most of its value comes from " + ", ".join(f"{w['word']} ({w['share']}%)" for w in lead) + ". "
        only = [w["word"] for w in words if w["only"]][:3]
        why += (f"No other candidate sentence mentions {', '.join(only)}." if only
                else "Its key words also appear in other sentences, so the credit is shared with them.")
        at = None
        for g in segs:
            if line[:25].lower() in g["text"].lower():
                at = int(g["start"])
                break
        out.append({"text": line, "at": at, "shap": round(vals[i], 3), "score": round(vals[i] / top, 2), "rank": rank[i], "of": len(sents),
                    "words": words, "why": why})
    out.sort(key=lambda x: -x["score"])
    res = {"engine": getattr(nlp.shap_values, "engine", "shap"),
            "note": ("SHAP importance: the summary is scored by how many of the lesson's key words it covers (rare, often-repeated words count more; "
                     "saying the same idea twice earns no extra). SHAP shares each word's credit fairly between the sentences that contain it. "
                     "Scores are relative to the top sentence."),
            "sentences": out, "terms": _terms(clean, segs, [k.keyword for k in keywords])}
    if len(_CACHE) > 50:
        _CACHE.clear()
    _CACHE[ck] = res
    return res
