"""Accuracy evaluation of the language identifier against human-tagged transcripts.

Gold file format (one segment per line, '#' lines ignored):
    Unsa/c ang/c atong/c topic/e karon/c        c = Bisaya, f = Filipino, e = English, o = name/number (ignored)
The classifier sees only the plain text; its word labels are compared with the human tags.
"""
import json
import math
import random
from datetime import datetime, timezone
from pathlib import Path

from . import language_id as L

EVAL_DIR = Path(__file__).resolve().parent.parent / "eval"
CODE = {"c": "ceb", "f": "fil", "e": "eng"}


def read_gold(path):
    rows = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        toks = []
        for item in line.split():
            w, _, t = item.rpartition("/")
            if w and t in CODE | {"o": 0}:
                toks.append((w, CODE.get(t)))
        if toks:
            rows.append(toks)
    return rows


def _run(rows, use_guess=True, smoothing=True):
    pairs, per_line = [], []
    for toks in rows:
        text = " ".join(w for w, _ in toks)
        lab = L.analyze(text, context=smoothing, use_guess=use_guess)
        got = [x["lang"] for x in lab]
        if len(got) != len(toks):  # tokenizer disagreement (rare): skip the line
            continue
        line_pairs = [(g, w, p) for (w, g), p in zip(toks, got) if g]
        pairs += [(g, p) for g, _, p in line_pairs]
        gold_c = {l: sum(1 for g, _, _ in line_pairs if g == l) for l in L.LANGS}
        pred_c = {l: sum(1 for _, _, p in line_pairs if p == l) for l in L.LANGS}
        n = len(line_pairs) or 1
        per_line.append(sum(abs(gold_c[l] - pred_c[l]) for l in L.LANGS) / 2 / n * 100)
    return pairs, per_line


def _metrics(pairs):
    cm = {g: {p: 0 for p in L.LANGS + ("none",)} for g in L.LANGS}
    for g, p in pairs:
        cm[g][p or "none"] += 1
    out = {"labels": {}, "confusion": cm}
    correct = sum(cm[l][l] for l in L.LANGS)
    total = len(pairs)
    for l in L.LANGS:
        tp = cm[l][l]
        fn = sum(cm[l].values()) - tp
        fp = sum(cm[g][l] for g in L.LANGS if g != l)
        pr = tp / (tp + fp) if tp + fp else 0
        rc = tp / (tp + fn) if tp + fn else 0
        f1 = 2 * pr * rc / (pr + rc) if pr + rc else 0
        out["labels"][l] = {"words": tp + fn, "precision": round(pr * 100, 1), "recall": round(rc * 100, 1),
                            "f1": round(f1 * 100, 1)}
    out["accuracy"] = round(100 * correct / total, 1) if total else 0
    out["macro_f1"] = round(sum(v["f1"] for v in out["labels"].values()) / 3, 1)
    out["words"] = total
    return out


def _ci(pairs, n_boot=400):
    """95% bootstrap interval for word accuracy."""
    if not pairs:
        return [0, 0]
    rnd = random.Random(7)
    accs = []
    for _ in range(n_boot):
        s = [pairs[rnd.randrange(len(pairs))] for _ in pairs]
        accs.append(100 * sum(g == p for g, p in s) / len(s))
    accs.sort()
    return [round(accs[int(.025 * n_boot)], 1), round(accs[int(.975 * n_boot)], 1)]


def evaluate(gold_files, use_guess=True):
    rows = []
    for f in gold_files:
        rows += read_gold(f)
    pairs, per_line = _run(rows, use_guess=use_guess)
    m = _metrics(pairs)
    m["accuracy_ci95"] = _ci(pairs)
    m["segments"] = len(rows)
    m["percent_error_per_segment"] = round(sum(per_line) / len(per_line), 1) if per_line else 0
    return m


SETS = [("final", "gold_final.txt", "Held-out: written after the system was frozen, scored once"),
        ("check", "gold_check.txt", "Checked once, then lexicon fixed (no longer independent)"),
        ("test", "gold_test.txt", "Seen while fixing errors (no longer independent)"),
        ("dev", "gold_dev.txt", "Used for tuning")]


def full_report():
    """Scores every gold set, two ablations on the held-out set, and any gold_own*.txt the team tags from real
    recordings. Writes eval/last_result.json (the admin Language Analytics page shows it)."""
    res = {"generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
           "wordfreq": L.have_wordfreq(), "cebuano_roots": len(L.roots()), "sets": []}
    for key, fn, note in SETS:
        p = EVAL_DIR / fn
        if p.exists():
            m = evaluate([p])
            m.update(key=key, note=note)
            res["sets"].append(m)
    own = sorted(EVAL_DIR.glob("gold_own*.txt"))
    if own:
        m = evaluate(own)
        m.update(key="own", note="Your own tagged recordings - this is the number to defend")
        res["sets"].insert(0, m)
    fin = EVAL_DIR / "gold_final.txt"
    if fin.exists():
        rows = read_gold(fin)
        res["ablation"] = {
            "full": _metrics(_run(rows)[0])["accuracy"],
            "no_context": _metrics(_run(rows, smoothing=False)[0])["accuracy"],
            "no_char_model": _metrics(_run(rows, use_guess=False)[0])["accuracy"]}
    (EVAL_DIR / "last_result.json").write_text(json.dumps(res, indent=2), encoding="utf-8")
    return res


def last_result():
    p = EVAL_DIR / "last_result.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None
