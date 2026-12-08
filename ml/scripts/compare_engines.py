"""Compare Whisper and the Cebuano CTC model (final-model-v2) on real Cebuano speech, by word error rate (WER).

Data: SilencioNetwork/cebuano-speech on Hugging Face (90 clips, CC BY-NC 4.0 = research use only, do not redistribute).
Run from the backend folder with the venv active:

    pip install datasets jiwer soundfile
    python ..\\ml\\scripts\\compare_engines.py --clips 8
    python ..\\ml\\scripts\\compare_engines.py --clips 8 --whisper openai/whisper-medium

Each clip is cut at pauses into <=30 s windows exactly like BOSES does, then decoded by each engine.
Lower WER is better. Write the numbers in your paper next to the model names and the number of clips used.
"""
import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))


def norm(t):
    t = re.sub(r"[^\w\s']", " ", t.lower())
    return re.sub(r"\s+", " ", t).strip()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--clips", type=int, default=8)
    ap.add_argument("--whisper", default=None, help="Whisper model id (default: BOSES_WHISPER_MODEL)")
    a = ap.parse_args()
    import numpy as np
    import jiwer
    from datasets import Audio, load_dataset
    import torch
    from app import config, ctc_engine, pipeline
    from app.textclean import clean_segment
    if a.whisper:
        config.WHISPER_MODEL = a.whisper
        pipeline.WHISPER_MODEL = a.whisper
    ds = load_dataset("SilencioNetwork/cebuano-speech", split="test").cast_column("audio", Audio(sampling_rate=16000))
    proc, model, dev = pipeline._whisper()
    refs, hyp = [], {"whisper": [], "ctc": [], "hybrid": []}
    for k in range(min(a.clips, len(ds))):
        row = ds[k]
        y = np.asarray(row["audio"]["array"], dtype="float32")
        cuts = pipeline.cut_points(y, 16000)
        w_txt, c_txt, h_txt = [], [], []
        for i in range(len(cuts) - 1):
            ch = y[cuts[i]:cuts[i + 1]]
            if len(ch) < 8000:
                continue
            wh, _ = pipeline._generate(proc, model, dev, ch, 16000, torch)
            ce, _ = clean_segment(ctc_engine.transcribe_chunk(ch, 16000, config.CEB_MODEL_DIR))
            w_txt.append(wh); c_txt.append(ce); h_txt.append(pipeline.pick_text(wh, ce))
        refs.append(norm(row["transcript"]))
        for key, parts in (("whisper", w_txt), ("ctc", c_txt), ("hybrid", h_txt)):
            hyp[key].append(norm(" ".join(parts)))
        print(f"clip {k + 1}/{a.clips} done", flush=True)
    print("\nWER on", len(refs), "clips (lower is better)")
    for key in ("whisper", "ctc", "hybrid"):
        print(f"  {key:8s} {100 * jiwer.wer(refs, hyp[key]):5.1f} %")


if __name__ == "__main__":
    main()
