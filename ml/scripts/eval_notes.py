"""Quality of keywords and flashcards for one BOSES session.

Run from the backend folder with the venv (pip install yake):
    python ..\\ml\\scripts\\eval_notes.py --session 12 --ref-keywords "plot, climax, rising action, exposition"
Prints
  * keyword precision / recall / F1 for BOSES and for YAKE (baseline), against the keywords a teacher picked
  * flashcard answerability: % of cards whose answer is stated in a real lesson sentence of the transcript
  * overview faithfulness: % of overview lines whose content words are spoken in the transcript
"""
import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))


def norm(s):
    return re.sub(r"[^a-z0-9' ]+", " ", s.lower()).strip()


def prf(pred, ref):
    P, R = {norm(x) for x in pred}, {norm(x) for x in ref}
    hit = len(P & R)
    p = hit / len(P) if P else 0
    r = hit / len(R) if R else 0
    return p, r, (2 * p * r / (p + r) if p + r else 0)


def load(session_id):
    from sqlalchemy import select
    from app.db import SessionLocal
    from app.models import ClassSession, WordFix
    from app.spelling import apply_fixes
    db = SessionLocal()
    try:
        s = db.get(ClassSession, session_id)
        fixes = list(db.scalars(select(WordFix).where(WordFix.session_id == session_id)))
        text = " ".join(apply_fixes(x.text, fixes) for x in s.segments)
        kws = [k.keyword for k in sorted(s.keywords, key=lambda k: k.score)]
        cards = [(c.question, c.answer) for c in s.flashcards]
        over = [x.content for x in s.summaries if x.summary_type == "abstractive"]
        return text, kws, cards, "\n".join(over).split("\n")
    finally:
        db.close()


def yake_keywords(text, n):
    import yake
    ex = yake.KeywordExtractor(lan="en", n=2, top=n)      # YAKE has no Bisaya list; English settings are its best case here
    return [k for k, _ in ex.extract_keywords(text)]


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--session", type=int, required=True)
    ap.add_argument("--ref-keywords", help="comma-separated keywords chosen by the teacher")
    a = ap.parse_args()
    from app import nlp, notes
    text, kws, cards, over = load(a.session)
    if a.ref_keywords:
        ref = [x.strip() for x in a.ref_keywords.split(",") if x.strip()]
        print(f"{'Keywords':12s}{'P':>7s}{'R':>7s}{'F1':>7s}")
        print(f"{'BOSES':12s}" + "".join(f"{v*100:6.1f}%" for v in prf(kws, ref)))
        try:
            print(f"{'YAKE':12s}" + "".join(f"{v*100:6.1f}%" for v in prf(yake_keywords(text, len(kws) or 8), ref)))
        except ImportError:
            print("YAKE not installed: pip install yake")
    sents = notes._split(text)
    ok = sum(notes.support(q, ans, sents) is not None for q, ans in cards)
    print(f"\nFlashcard answerability: {ok}/{len(cards)}" + (f" = {ok/len(cards)*100:.0f}%" if cards else ""))
    v = notes.Vocab(text)
    lines = [x for x in over if x.strip() and not x.startswith("No overview")]
    good = sum(v.share(x) >= 0.35 for x in lines)
    print(f"Overview faithfulness:   {good}/{len(lines)}" + (f" = {good/len(lines)*100:.0f}%" if lines else ""))
