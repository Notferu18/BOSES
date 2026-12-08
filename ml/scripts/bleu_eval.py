r"""Score BOSES output against text YOU wrote or corrected (the reference).

Run from the backend folder, with the venv active:
    pip install sacrebleu jiwer
    cd C:\BOSES\ai-service\backend
    python ..\ml\scripts\bleu_eval.py --session 12 --ref-transcript ref_transcript.txt --ref-overview ref_overview.txt

  --session N          the session id in the address bar when you open it (or see Raw Audio)
  --ref-transcript F   the transcript, corrected by hand (a plain text file)
  --ref-overview F     a summary written by a person (a plain text file)
  --hyp-transcript F / --hyp-overview F   score a text file instead of what is stored for the session

Scores:
  BLEU   0-100, how many word groups (1 to 4 words) match the reference. Higher is better.
  chrF   0-100, same idea on characters. Kinder to Bisaya spelling differences.
  WER    % of words wrong in the transcript. Lower is better. (transcript only)
Low BLEU on summaries is normal: two good summaries can use different words. Report it with the reference you used.
"""
import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))
sys.path.insert(0, ".")


def norm(t):
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s'-]", " ", t.lower())).strip()


def read(p):
    return Path(p).read_text(encoding="utf-8").strip()


def stored(session_id):
    from app.db import SessionLocal
    from app.models import ClassSession, Summary, TranscriptSegment, WordFix
    from app.spelling import apply_fixes
    with SessionLocal() as db:
        s = db.get(ClassSession, session_id)
        if s is None:
            sys.exit(f"No session {session_id}")
        segs = db.query(TranscriptSegment).filter_by(session_id=session_id).order_by(TranscriptSegment.start_time).all()
        text = apply_fixes(" ".join(x.text for x in segs), db.query(WordFix).filter_by(session_id=session_id).all())
        ov = db.query(Summary).filter_by(session_id=session_id, summary_type="abstractive", is_placeholder=False).first()
        return text, (ov.content if ov else "")


def score(name, hyp, ref, with_wer=False):
    import sacrebleu
    h, r = norm(hyp), norm(ref)
    if not h or not r:
        print(f"{name}: nothing to compare"); return
    bleu = sacrebleu.corpus_bleu([h], [[r]])
    chrf = sacrebleu.corpus_chrf([h], [[r]])
    line = f"{name}: BLEU {bleu.score:.1f}   chrF {chrf.score:.1f}"
    if with_wer:
        import jiwer
        line += f"   WER {100 * jiwer.wer(r, h):.1f}%"
    print(line + f"   (hypothesis {len(h.split())} words, reference {len(r.split())} words)")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--session", type=int)
    ap.add_argument("--ref-transcript"); ap.add_argument("--ref-overview")
    ap.add_argument("--hyp-transcript"); ap.add_argument("--hyp-overview")
    a = ap.parse_args()
    ht = ho = ""
    if a.session:
        ht, ho = stored(a.session)
    if a.hyp_transcript: ht = read(a.hyp_transcript)
    if a.hyp_overview: ho = read(a.hyp_overview)
    if a.ref_transcript: score("Transcript", ht, read(a.ref_transcript), with_wer=True)
    if a.ref_overview: score("Overview  ", ho, read(a.ref_overview))
    if not (a.ref_transcript or a.ref_overview):
        ap.print_help()


if __name__ == "__main__":
    main()
