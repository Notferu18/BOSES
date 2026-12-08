"""BOSES speaker service (runs in WSL2, uses NVIDIA NeMo TitaNet-Large).

Start (inside WSL, venv active, from this folder):
    uvicorn server:app --host 127.0.0.1 --port 8002

POST /embed  : audio (16 kHz mono WAV) -> one voice embedding (used to enrol the teacher)
POST /label  : audio + teacher embedding -> cosine similarity to the teacher per short window
Audio is processed in memory/temp and never stored by this service.
"""
import io
import json

import numpy as np
import soundfile as sf
from fastapi import FastAPI, File, Form, HTTPException, UploadFile

app = FastAPI(title="BOSES speaker service")
_model = {}
SR = 16000
SILENCE_RMS = 0.003


def model():
    if "m" not in _model:
        import torch
        from nemo.collections.asr.models import EncDecSpeakerLabelModel
        m = EncDecSpeakerLabelModel.from_pretrained("titanet_large")
        dev = "cuda" if torch.cuda.is_available() else "cpu"
        _model["m"] = m.to(dev).eval()
        _model["dev"] = dev
    return _model["m"], _model["dev"]


def read(upload: UploadFile):
    y, sr = sf.read(io.BytesIO(upload.file.read()), dtype="float32")
    if y.ndim > 1:
        y = y.mean(axis=1)
    if sr != SR:
        raise HTTPException(400, f"Audio must be {SR} Hz mono WAV (got {sr})")
    return y


def embed_batch(chunks):
    import torch
    m, dev = model()
    n = max(len(c) for c in chunks)
    x = np.zeros((len(chunks), n), dtype="float32")
    lens = []
    for i, c in enumerate(chunks):
        x[i, :len(c)] = c
        lens.append(len(c))
    with torch.no_grad():
        _, emb = m.forward(input_signal=torch.from_numpy(x).to(dev),
                           input_signal_length=torch.tensor(lens, dtype=torch.long).to(dev))
    e = emb.cpu().numpy()
    return e / np.linalg.norm(e, axis=1, keepdims=True)


@app.get("/health")
def health():
    return {"ok": True}


@app.post("/embed")
def embed(file: UploadFile = File(...)):
    y = read(file)
    win = 3 * SR
    chunks = [y[i:i + win] for i in range(0, len(y) - win + 1, win)
              if float(np.sqrt(np.mean(y[i:i + win] ** 2))) >= SILENCE_RMS]
    if not chunks:
        raise HTTPException(422, "No clear speech found in the sample")
    e = embed_batch(chunks).mean(axis=0)
    e = e / np.linalg.norm(e)
    return {"embedding": e.tolist(), "voiced_seconds": len(chunks) * 3.0}


@app.post("/label")
def label(file: UploadFile = File(...), teacher: str = Form(...), win: float = Form(1.5), hop: float = Form(0.75)):
    y = read(file)
    t = np.array(json.loads(teacher), dtype="float32")
    t = t / np.linalg.norm(t)
    w, hp = int(win * SR), int(hop * SR)
    starts = list(range(0, max(len(y) - w, 0) + 1, hp)) or [0]
    out, idx, chunks = [], [], []
    for i, s in enumerate(starts):
        c = y[s:s + w]
        voiced = len(c) >= SR // 2 and float(np.sqrt(np.mean(c ** 2))) >= SILENCE_RMS
        out.append({"start": s / SR, "end": min(s + w, len(y)) / SR, "sim": None})
        if voiced:
            idx.append(i); chunks.append(c)
    for b in range(0, len(chunks), 32):
        sims = embed_batch(chunks[b:b + 32]) @ t
        for j, sim in zip(idx[b:b + 32], sims):
            out[j]["sim"] = float(sim)
    return {"windows": out}
