import argparse
from pathlib import Path
import torch, librosa
from transformers import WhisperProcessor, WhisperForConditionalGeneration

ap = argparse.ArgumentParser()
ap.add_argument("audio")
ap.add_argument("--language", default=None)             # e.g. Tagalog (optional)
ap.add_argument("--model", default="openai/whisper-base")  # try openai/whisper-small
a = ap.parse_args()

dev = "cuda" if torch.cuda.is_available() else "cpu"
print(f"Loading {a.model} on {dev}...")
proc = WhisperProcessor.from_pretrained(a.model)
model = WhisperForConditionalGeneration.from_pretrained(a.model).to(dev).eval()

y, _ = librosa.load(a.audio, sr=16000, mono=True)
step = 30 * 16000                                        # Whisper reads 30-sec windows
texts = []
for i in range(0, len(y), step):
    feats = proc(y[i:i+step], sampling_rate=16000,
                 return_tensors="pt").input_features.to(dev)
    kw = {"task": "transcribe"}
    if a.language:
        kw["language"] = a.language
    with torch.no_grad():
        ids = model.generate(feats, **kw)
    texts.append(proc.batch_decode(ids, skip_special_tokens=True)[0].strip())

text = " ".join(texts)
Path("outputs").mkdir(exist_ok=True)
out = Path("outputs") / (Path(a.audio).stem + "_transcript.txt")
out.write_text(text, encoding="utf-8")
print("\nBaseline transcription\n" + "=" * 40 + "\n" + text)
print(f"\nSaved to: {out}")
