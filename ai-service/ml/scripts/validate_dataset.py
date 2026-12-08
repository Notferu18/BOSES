"""Check the BOSES dataset manifest before any evaluation or training.

Usage (from the ai-service folder, venv active):
    python scripts/validate_dataset.py
    python scripts/validate_dataset.py dataset/metadata/metadata_sample.csv
"""
import sys
from collections import Counter, defaultdict
from pathlib import Path

import soundfile as sf

from boses_utils import (REQUIRED_COLUMNS, VALID_ROLES, VALID_SPLITS,
                         read_manifest, split_tags, truthy)

manifest = Path(sys.argv[1] if len(sys.argv) > 1 else "dataset/metadata/metadata.csv")
if not manifest.exists():
    sys.exit(f"Manifest not found: {manifest}\n"
             "Copy dataset/metadata/metadata_sample.csv to metadata.csv and edit it.")

cols, rows = read_manifest(manifest)
errors, warnings = [], []

missing = [c for c in REQUIRED_COLUMNS if c not in cols]
if missing:
    sys.exit(f"ERROR: missing columns: {missing}")

seen = set()
hours = defaultdict(float)
split_count = Counter()
lang_count = Counter()
session_splits = defaultdict(set)

for n, r in enumerate(rows, start=2):  # row 1 is the header
    uid = r["utterance_id"].strip()
    where = f"row {n} ({uid or 'no id'})"
    if not uid:
        errors.append(f"{where}: empty utterance_id")
    elif uid in seen:
        errors.append(f"{where}: duplicate utterance_id")
    seen.add(uid)

    if not r["transcript"].strip():
        errors.append(f"{where}: empty transcript")
    if not truthy(r["transcript_verified"]):
        warnings.append(f"{where}: transcript not verified (exclude from training/testing)")

    split = r["split"].strip().lower()
    if split not in VALID_SPLITS:
        errors.append(f"{where}: split must be train/validation/test, got '{r['split']}'")
    if r["speaker_role"].strip().lower() not in VALID_ROLES:
        errors.append(f"{where}: speaker_role must be Teacher or Student")
    if not split_tags(r["language_tags"]):
        errors.append(f"{where}: language_tags is empty")
    if not r["session_code"].strip():
        errors.append(f"{where}: session_code is empty")
    if not r["consent_record_code"].strip():
        errors.append(f"{where}: consent_record_code is empty (no consent = do not use)")

    p = Path(r["audio_path"])
    if not p.exists():
        errors.append(f"{where}: audio file not found: {p}")
        continue
    try:
        info = sf.info(str(p))
    except Exception as e:
        errors.append(f"{where}: cannot read audio ({e})")
        continue
    if info.samplerate != 16000 or info.channels != 1:
        errors.append(f"{where}: audio must be 16 kHz mono, got "
                      f"{info.samplerate} Hz / {info.channels} ch")
    if info.duration < 0.5:
        warnings.append(f"{where}: very short clip ({info.duration:.2f}s)")
    if info.duration > 30:
        warnings.append(f"{where}: clip longer than 30s ({info.duration:.0f}s); "
                        "split into shorter utterances for training")

    split_count[split] += 1
    hours[split] += info.duration / 3600
    for t in split_tags(r["language_tags"]):
        lang_count[t] += 1
    session_splits[r["session_code"].strip()].add(split)

for s, sp in session_splits.items():
    if len(sp) > 1:
        errors.append(f"LEAKAGE: session '{s}' appears in several splits {sorted(sp)}. "
                      "Split by whole session or speaker.")

print(f"Manifest: {manifest}  |  rows: {len(rows)}")
print("\nUtterances per split:", dict(split_count))
print("Hours per split:", {k: round(v, 3) for k, v in hours.items()})
print("Language tags:", dict(lang_count))
print(f"\nWarnings: {len(warnings)}")
for w in warnings[:30]:
    print("  -", w)
print(f"Errors: {len(errors)}")
for e in errors[:50]:
    print("  -", e)
if len(errors) > 50:
    print(f"  ... and {len(errors) - 50} more")
print("\nRESULT:", "FAILED" if errors else "OK")
sys.exit(1 if errors else 0)
