"""Teacher/Student labeling. Calls the speaker service (NeMo TitaNet, WSL2) and maps results to transcript segments."""
import json

import requests

from .config import SPEAKER_THRESHOLD, SPEAKER_URL


class SpeakerError(Exception):
    pass


def enabled() -> bool:
    return bool(SPEAKER_URL)


def _post(path, wav_path, data=None, timeout=600):
    try:
        with open(wav_path, "rb") as f:
            r = requests.post(SPEAKER_URL + path, files={"file": ("a.wav", f, "audio/wav")}, data=data or {}, timeout=timeout)
    except requests.RequestException:
        raise SpeakerError("Speaker service is not reachable. Start it in WSL (see docs/SPEAKER.md).")
    if r.status_code != 200:
        try:
            msg = r.json().get("detail", "")
        except Exception:
            msg = ""
        raise SpeakerError(msg or f"Speaker service error {r.status_code}")
    return r.json()


def enrol(wav_path: str):
    """Return (embedding list, voiced_seconds)."""
    if not enabled():
        raise SpeakerError("Speaker labeling is not turned on (BOSES_SPEAKER_URL is empty).")
    j = _post("/embed", wav_path, timeout=120)
    return j["embedding"], j["voiced_seconds"]


def windows(wav_path: str, embedding: list):
    return _post("/label", wav_path, {"teacher": json.dumps(embedding)})["windows"]


def label_segments(segments, wins, threshold=SPEAKER_THRESHOLD, lo=0.3, hi=0.7):
    """segments: [(start, end, text)]; wins: [{start,end,sim|None}]. Returns one label per segment:
    Teacher / Student / Mixed / Unlabeled (no clear speech in the audio for that segment)."""
    labels = []
    for a, b, _ in segments:
        teacher = student = 0.0
        for w in wins:
            if w["sim"] is None:
                continue
            ov = min(b, w["end"]) - max(a, w["start"])
            if ov <= 0:
                continue
            if w["sim"] >= threshold:
                teacher += ov
            else:
                student += ov
        total = teacher + student
        if total <= 0:
            labels.append("Unlabeled")
            continue
        share = teacher / total
        labels.append("Teacher" if share >= hi else "Student" if share <= lo else "Mixed")
    return labels
