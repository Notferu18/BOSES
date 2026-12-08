"""Shared helpers for BOSES scripts."""
import csv
import re
import unicodedata
from pathlib import Path

REQUIRED_COLUMNS = [
    "utterance_id", "audio_path", "transcript", "language_tags",
    "contains_code_switching", "speaker_role", "session_code",
    "split", "transcript_verified", "consent_record_code",
]
VALID_SPLITS = {"train", "validation", "test"}
VALID_ROLES = {"teacher", "student"}


def truthy(v):
    return str(v).strip().lower() in {"true", "1", "yes", "y"}


def split_tags(v):
    """'Bisaya;English' or 'Bisaya, English' -> ['bisaya', 'english']"""
    return [t.strip().lower() for t in re.split(r"[;,|]", str(v)) if t.strip()]


def normalize_text(s):
    """Same normalization for baseline and fine-tuned outputs (lowercase,
    no punctuation, collapsed spaces). Do NOT change it between experiments."""
    s = unicodedata.normalize("NFKC", str(s)).lower()
    s = re.sub(r"[^\w\s']", " ", s)
    s = s.replace("'", "")
    return re.sub(r"\s+", " ", s).strip()


def read_manifest(path):
    with open(path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        return reader.fieldnames or [], list(reader)


def transcribe_file(path, proc, model, dev, language=None):
    """Transcribe one audio file with a Hugging Face Whisper model (30 s windows)."""
    import librosa
    import torch

    y, _ = librosa.load(path, sr=16000, mono=True)
    step = 30 * 16000
    texts = []
    for i in range(0, len(y), step):
        feats = proc(y[i:i + step], sampling_rate=16000,
                     return_tensors="pt").input_features.to(dev)
        kw = {"task": "transcribe"}
        if language:
            kw["language"] = language
        with torch.no_grad():
            ids = model.generate(feats, **kw)
        texts.append(proc.batch_decode(ids, skip_special_tokens=True)[0].strip())
    return " ".join(t for t in texts if t)
