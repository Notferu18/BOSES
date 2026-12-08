"""Dictionary-based spelling hints for Bisaya words. Suggestions only; a teacher approves every change."""
import difflib
import json
import re
import subprocess
from pathlib import Path

from fastapi import HTTPException

BASE = Path(__file__).resolve().parent.parent
TOOL = BASE / "tools" / "stem_words.js"
ROOTS = BASE / "dictionary" / "cebuano_roots.txt"
IGNORE = BASE / "dictionary" / "ignore_words.txt"
WORD = re.compile(r"[A-Za-zñÑ]+")
_roots_cache = None


def _roots():
    global _roots_cache
    if _roots_cache is None:
        if not ROOTS.exists():
            raise HTTPException(503, "Dictionary not set up. Run: node tools/export_roots.js")
        _roots_cache = sorted({w for w in ROOTS.read_text(encoding="utf-8").split() if w.isalpha() and len(w) > 2})
    return _roots_cache


def _ignore():
    if not IGNORE.exists():
        return set()
    lines = (l.split("#")[0] for l in IGNORE.read_text(encoding="utf-8").splitlines())
    return {w.lower() for l in lines for w in l.split()}


def check_text(text: str, min_len: int = 4, n_suggest: int = 3):
    """Return [(word, [suggestions])] for words with no known root."""
    skip = _ignore()
    tokens = sorted({w.lower() for w in WORD.findall(text) if len(w) >= min_len and w.lower() not in skip})
    if not tokens:
        return []
    try:
        p = subprocess.run(["node", str(TOOL)], input=json.dumps(tokens), capture_output=True, text=True,
                           encoding="utf-8", cwd=BASE, timeout=60)
    except (FileNotFoundError, subprocess.TimeoutExpired):
        raise HTTPException(503, "Node.js is needed for the spelling check (node not found)")
    if p.returncode:
        raise HTTPException(503, "Spelling tool failed. Run: npm i cebuano-stemmer  (in the backend folder)")
    info = json.loads(p.stdout)
    roots, out = _roots(), []
    for w in tokens:
        r = info[w]
        if r["known"] or any(len(x) > 2 for x in r["roots"]):
            continue
        out.append((w, difflib.get_close_matches(w, roots, n=n_suggest, cutoff=0.78)))
    return out


def apply_fixes(text: str, fixes) -> str:
    """Replace whole words using accepted fixes (keeps a leading capital)."""
    for f in fixes:
        if f.status != "accepted" or not f.replacement:
            continue

        def sub(m, rep=f.replacement):
            return rep[:1].upper() + rep[1:] if m.group(0)[:1].isupper() else rep
        text = re.sub(r"(?<![A-Za-zñÑ])" + re.escape(f.word) + r"(?![A-Za-zñÑ])", sub, text, flags=re.IGNORECASE)
    return text
