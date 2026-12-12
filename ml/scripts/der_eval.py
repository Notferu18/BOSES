"""Diarization error rate (DER) for BOSES teacher/student separation.

Run from the backend folder with the venv:
    python ..\\ml\\scripts\\der_eval.py --session 12 --ref ref_session12.csv
ref CSV (you label by listening, any text editor):
    start,end,speaker
    0.0,35.5,Teacher
    35.5,41.0,Student
Speaker names must match the roles BOSES writes (Teacher / Student). Gaps = silence.
DER = (missed speech + false alarm + confusion) / reference speech, on a 10 ms grid, no forgiveness collar
(--collar 0.25 forgives 250 ms around each reference boundary, the usual setting).
Also prints teacher precision / recall / F1 by time.
"""
import argparse
import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))
STEP = 0.01


def load_ref(path):
    rows = []
    with open(path, newline="", encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            rows.append((float(r["start"]), float(r["end"]), r["speaker"].strip().capitalize()))
    return rows


def load_hyp(session_id):
    from sqlalchemy import select
    from app.db import SessionLocal
    from app.models import TranscriptSegment
    db = SessionLocal()
    try:
        segs = db.scalars(select(TranscriptSegment).where(TranscriptSegment.session_id == session_id)
                          .order_by(TranscriptSegment.start_time))
        return [(s.start_time, s.end_time, (s.speaker_role or "Unlabeled").capitalize()) for s in segs]
    finally:
        db.close()


def grid(rows, n):
    g = [None] * n
    for a, b, spk in rows:
        for i in range(max(0, int(a / STEP)), min(n, int(b / STEP))):
            g[i] = spk
    return g


def der(ref, hyp, collar=0.0):
    end = max([b for _, b, _ in ref + hyp] + [0])
    n = int(end / STEP) + 1
    R, H = grid(ref, n), grid(hyp, n)
    skip = [False] * n
    if collar:
        c = int(collar / STEP)
        for a, b, _ in ref:
            for edge in (int(a / STEP), int(b / STEP)):
                for i in range(max(0, edge - c), min(n, edge + c)):
                    skip[i] = True
    miss = fa = conf = tot = 0
    tp = fp = fn = 0
    for i in range(n):
        if skip[i]:
            continue
        r, h = R[i], H[i]
        h = h if h in ("Teacher", "Student") else None     # 'Unlabeled' counts as no decision
        if r:
            tot += 1
            if h is None:
                miss += 1
            elif h != r:
                conf += 1
        elif h:
            fa += 1
        if h == "Teacher" and r == "Teacher":
            tp += 1
        elif h == "Teacher":
            fp += 1
        elif r == "Teacher":
            fn += 1
    d = (miss + fa + conf) / tot if tot else float("nan")
    p = tp / (tp + fp) if tp + fp else 0
    rc = tp / (tp + fn) if tp + fn else 0
    f1 = 2 * p * rc / (p + rc) if p + rc else 0
    return {"DER": d, "missed": miss / tot, "false_alarm": fa / tot, "confusion": conf / tot,
            "teacher_precision": p, "teacher_recall": rc, "teacher_F1": f1, "ref_speech_s": tot * STEP}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--session", type=int, help="BOSES session id (reads its segments from the database)")
    ap.add_argument("--hyp", help="or a CSV with the same columns instead of --session")
    ap.add_argument("--ref")
    ap.add_argument("--collar", type=float, default=0.25)
    ap.add_argument("--export-draft", metavar="FILE", help="write BOSES's current segments to FILE as a starting point; correct it by ear, then run again with --ref")
    a = ap.parse_args()
    if a.export_draft:
        rows = load_hyp(a.session)
        with open(a.export_draft, "w", newline="", encoding="utf-8") as f:
            f.write("start,end,speaker\n")
            for s, e, spk in rows:
                f.write(f"{s:.1f},{e:.1f},{spk}\n")
        print(f"Wrote {len(rows)} rows to {a.export_draft}. Listen to the audio, fix every wrong speaker and time, delete Unlabeled rows you can't judge, then run with --ref.")
        sys.exit(0)
    if not a.ref:
        ap.error("--ref is required")
    hyp = load_hyp(a.session) if a.session else load_ref(a.hyp)
    r = der(load_ref(a.ref), hyp, a.collar)
    for k, v in r.items():
        print(f"{k:18s} {v:8.3f}" if k == "ref_speech_s" else f"{k:18s} {v*100:6.1f} %")
