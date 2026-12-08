import sys
from pathlib import Path
import librosa, soundfile as sf

if len(sys.argv) < 2:
    sys.exit('Usage: python scripts/prepare_audio.py "path\\to\\audio.wav"')
src = Path(sys.argv[1])
out_dir = Path("dataset/processed")
out_dir.mkdir(parents=True, exist_ok=True)
out = out_dir / f"{src.stem}_16k.wav"
y, _ = librosa.load(src, sr=16000, mono=True)   # mono, 16 kHz
sf.write(out, y, 16000, subtype="PCM_16")       # 16-bit PCM WAV
print(f"Saved {out} ({len(y)/16000:.1f} seconds). Original file unchanged.")
