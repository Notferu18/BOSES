"""Convert every new recording in dataset/raw into a 16 kHz mono WAV in dataset/processed.
Originals are never changed. Already-converted files are skipped.

Usage (run from the ai-service folder, venv active):
    python scripts/convert_raw.py
"""
import shutil
import subprocess
import sys
from pathlib import Path

RAW = Path("dataset/raw")
OUT = Path("dataset/processed")
EXTS = {".wav", ".mp3", ".m4a", ".webm", ".flac", ".ogg", ".aac"}

if shutil.which("ffmpeg") is None:
    sys.exit("ffmpeg not found. Reopen the terminal or install it: winget install Gyan.FFmpeg")

RAW.mkdir(parents=True, exist_ok=True)
OUT.mkdir(parents=True, exist_ok=True)

files = [f for f in sorted(RAW.rglob("*")) if f.is_file() and f.suffix.lower() in EXTS]
if not files:
    sys.exit("No audio found in dataset/raw. Put recordings there first.")

done = skipped = failed = 0
for f in files:
    dst = OUT / f"{f.stem}_16k.wav"
    if dst.exists():
        skipped += 1
        continue
    r = subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-i", str(f),
         "-vn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", str(dst)],
        capture_output=True, text=True)
    if r.returncode == 0:
        print("Converted:", dst)
        done += 1
    else:
        print("FAILED:", f, "\n", r.stderr.strip())
        failed += 1

print(f"\nDone. converted={done} skipped={skipped} failed={failed}")
