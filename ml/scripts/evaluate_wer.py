"""Score a Whisper model on the BOSES manifest with Word Error Rate (WER) and CER.

Usage (from the ai-service folder, venv active):
    python scripts/evaluate_wer.py --split test
    python scripts/evaluate_wer.py --split test --model openai/whisper-small
    python scripts/evaluate_wer.py --split test --model models/finetuned/my-checkpoint

Run it with the SAME manifest and split for the baseline and the fine-tuned model.
Only rows with transcript_verified = true are scored.
"""
import argparse
import csv
from collections import defaultdict
from pathlib import Path

import jiwer
import torch
from transformers import WhisperForConditionalGeneration, WhisperProcessor

from boses_utils import (normalize_text, read_manifest, split_tags,
                         transcribe_file, truthy)

ap = argparse.ArgumentParser()
ap.add_argument("--manifest", default="dataset/metadata/metadata.csv")
ap.add_argument("--split", default="test")
ap.add_argument("--model", default="openai/whisper-base")
ap.add_argument("--language", default=None, help="optional hint, e.g. Tagalog")
a = ap.parse_args()

_, rows = read_manifest(a.manifest)
rows = [r for r in rows
        if r["split"].strip().lower() == a.split and truthy(r["transcript_verified"])]
if not rows:
    raise SystemExit(f"No verified rows in split '{a.split}' of {a.manifest}")

dev = "cuda" if torch.cuda.is_available() else "cpu"
print(f"Model: {a.model} on {dev} | split: {a.split} | utterances: {len(rows)}")
proc = WhisperProcessor.from_pretrained(a.model)
model = WhisperForConditionalGeneration.from_pretrained(a.model).to(dev).eval()

results = []
for i, r in enumerate(rows, 1):
    hyp = transcribe_file(r["audio_path"], proc, model, dev, a.language)
    ref_n, hyp_n = normalize_text(r["transcript"]), normalize_text(hyp)
    if not ref_n:
        print(f"Skipping {r['utterance_id']}: reference empty after normalization")
        continue
    results.append({"utterance_id": r["utterance_id"], "reference": ref_n,
                    "hypothesis": hyp_n, "tags": split_tags(r["language_tags"]),
                    "code_switch": truthy(r["contains_code_switching"]),
                    "wer": jiwer.wer(ref_n, hyp_n)})
    print(f"[{i}/{len(rows)}] {r['utterance_id']}  WER={results[-1]['wer']:.2f}")


def score(subset):
    refs = [x["reference"] for x in subset]
    hyps = [x["hypothesis"] for x in subset]
    return jiwer.wer(refs, hyps), jiwer.cer(refs, hyps)


print("\n" + "=" * 50)
w, c = score(results)
print(f"OVERALL   n={len(results):<4} WER={w*100:6.1f}%  CER={c*100:6.1f}%")
groups = defaultdict(list)
for x in results:
    for t in x["tags"]:
        groups[f"lang:{t}"].append(x)
    if x["code_switch"]:
        groups["code-switched"].append(x)
for g, items in sorted(groups.items()):
    w, c = score(items)
    print(f"{g:<14}n={len(items):<4} WER={w*100:6.1f}%  CER={c*100:6.1f}%")
print("Note: WER can exceed 100% when the model adds many extra words.")

Path("outputs").mkdir(exist_ok=True)
out = Path("outputs") / f"wer_{a.model.replace('/', '_').replace(chr(92), '_')}_{a.split}.csv"
with open(out, "w", newline="", encoding="utf-8") as f:
    wr = csv.writer(f)
    wr.writerow(["utterance_id", "wer", "reference", "hypothesis"])
    for x in results:
        wr.writerow([x["utterance_id"], round(x["wer"], 4), x["reference"], x["hypothesis"]])
print("Saved per-utterance results to", out)
