"""Flag Bisaya words in a transcript that have no known root, and suggest close roots.

Suggestions only: nothing is changed. A teacher decides. English/Tagalog words, names and
slang will often be flagged too, so treat a flag as a hint, not an error.

Run from the backend folder (needs Node + `npm i cebuano-stemmer`, and `node tools/export_roots.js` once):
    python scripts/check_spelling.py outputs/test_audio_16k_transcript.txt
    python scripts/check_spelling.py --text "nagkaon mi sa balai"
"""
import argparse, difflib, json, re, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOOL = ROOT / "tools" / "stem_words.js"
ROOTS = ROOT / "dictionary" / "cebuano_roots.txt"
IGNORE = ROOT / "dictionary" / "ignore_words.txt"
WORD = re.compile(r"[A-Za-zñÑ]+")


def load_roots():
    if not ROOTS.exists():
        sys.exit("Missing dictionary/cebuano_roots.txt. Run: node tools/export_roots.js")
    return sorted({w for w in ROOTS.read_text(encoding="utf-8").split() if w.isalpha() and len(w) > 2})


def load_ignore():
    if not IGNORE.exists():
        return set()
    lines = (l.split("#")[0] for l in IGNORE.read_text(encoding="utf-8").splitlines())
    return {w.lower() for l in lines for w in l.split()}


def stem(words):
    p = subprocess.run(["node", str(TOOL)], input=json.dumps(words), capture_output=True, text=True, encoding="utf-8", cwd=ROOT)
    if p.returncode:
        sys.exit("node failed: " + p.stderr[:300])
    return json.loads(p.stdout)


def check(text, min_len=4, n_suggest=3):
    skip = load_ignore()
    tokens = sorted({w.lower() for w in WORD.findall(text) if len(w) >= min_len and w.lower() not in skip})
    info = stem(tokens)
    roots = load_roots()
    out = []
    for w in tokens:
        r = info[w]
        if r["known"] or any(len(x) > 2 for x in r["roots"]):
            continue
        near = difflib.get_close_matches(w, roots, n=n_suggest, cutoff=0.78)
        out.append((w, near))
    return tokens, out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("file", nargs="?")
    ap.add_argument("--text")
    a = ap.parse_args()
    text = a.text if a.text else Path(a.file).read_text(encoding="utf-8")
    tokens, flagged = check(text)
    print(f"{len(tokens)} distinct words checked, {len(flagged)} not found in the dictionary\n")
    for w, near in flagged:
        print(f"  {w:18} ->  {', '.join(near) if near else '(no close match)'}")
