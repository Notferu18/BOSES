"""Optional second speech engine: a Cebuano wav2vec2-CTC model (e.g. the team's 'final-model-v2' folder).

It only knows Cebuano letters (no punctuation, no capitals, no English), so BOSES uses it either alone
(BOSES_ASR_ENGINE=ceb) or next to Whisper (BOSES_ASR_ENGINE=hybrid, see pipeline.py).
Folder needed (from Hugging Face / Drive): config.json, model.safetensors, vocab.json, preprocessor_config.json.
"""
from typing import Any
import json
import re
from pathlib import Path

_cache = {}


def ctc_greedy(ids, id2tok, pad_id, delimiter="|"):
    """CTC greedy decode: merge repeats, drop blanks, join letters. Pure function so it can be tested without a model."""
    out, prev = [], None
    for i in ids:
        if i != prev and i != pad_id:
            out.append(id2tok.get(i, ""))
        prev = i
    text = "".join(out).replace(delimiter, " ")
    text = re.sub(r"(?<=[a-z])\d", "", text)          # vocab writes accented vowels as a1 e1 i1 o1 u1: keep the plain vowel
    text = re.sub(r"<[^>]+>", "", text)
    return re.sub(r"\s+", " ", text).strip()


def tidy(text: str) -> str:
    """Sentence-case the raw letters so they read like the rest of the transcript."""
    text = text.strip()
    return (text[:1].upper() + text[1:] + ("" if text[-1:] in ".?!" or not text else ".")) if text else ""


def load(model_dir: str):
    if "m" not in _cache:
        import torch
        from transformers import Wav2Vec2ForCTC
        p = Path(model_dir)
        if not (p / "model.safetensors").exists() and not (p / "pytorch_model.bin").exists():
            raise RuntimeError(f"Cebuano model not found in {p}. Put the final-model-v2 files there (see docs).")
        vocab = json.loads((p / "vocab.json").read_text(encoding="utf-8"))
        id2tok = {v: k for k, v in vocab.items()}
        dev = "cuda" if torch.cuda.is_available() else "cpu"
        model: Any = Wav2Vec2ForCTC.from_pretrained(str(p))   # transformers' stubs mistype .to()
        model = model.to(dev).eval()
        _cache["m"] = (model, id2tok, int(model.config.pad_token_id), dev)
    return _cache["m"]


def transcribe_chunk(chunk, sr, model_dir: str, with_conf: bool = False):
    """chunk: float32 mono numpy array at 16 kHz (up to ~30 s). Returns tidy text ('' when nothing was heard).
    With with_conf=True returns (text, words) where words = [[word, confidence], ...]."""
    import numpy as np
    import torch
    model, id2tok, pad, dev = load(model_dir)
    x = chunk.astype("float32")
    if len(x) < sr // 2:
        return ("", []) if with_conf else ""
    x = (x - x.mean()) / (x.std() + 1e-7)               # same normalisation as preprocessor_config (do_normalize)
    with torch.no_grad():
        logits = model(torch.from_numpy(x)[None].to(dev)).logits[0]
        probs = logits.softmax(-1).max(-1).values.tolist() if with_conf else None
    ids = logits.argmax(-1).tolist()
    text = tidy(ctc_greedy(ids, id2tok, pad))
    if not with_conf:
        return text
    try:
        from .confidence import words_from_ctc
        words = words_from_ctc(ids, probs, id2tok, pad)
    except Exception:
        words = []
    return text, words


def unload():
    """Free the model (and GPU memory) after a recording."""
    _cache.clear()
    try:
        import gc, torch
        gc.collect()
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
    except Exception:
        pass
