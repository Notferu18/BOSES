"""Stand-in for server.py with the same API but no NeMo. Used to test the BOSES app without WSL/GPU.
Pretends the teacher speaks in 6 s blocks and the students in the next 3 s.
    uvicorn fake_server:app --port 8002
"""
import io

import soundfile as sf
from fastapi import FastAPI, File, Form, UploadFile

app = FastAPI()


@app.get("/health")
def health():
    return {"ok": True}


@app.post("/embed")
def embed(file: UploadFile = File(...)):
    y, sr = sf.read(io.BytesIO(file.file.read()))
    return {"embedding": [1.0] + [0.0] * 191, "voiced_seconds": len(y) / sr}


@app.post("/label")
def label(file: UploadFile = File(...), teacher: str = Form(...), win: float = Form(1.5), hop: float = Form(0.75)):
    y, sr = sf.read(io.BytesIO(file.file.read()))
    dur, out, t = len(y) / sr, [], 0.0
    while t < dur:
        out.append({"start": t, "end": min(t + win, dur), "sim": 0.9 if (t % 9) < 6 else 0.1})
        t += hop
    return {"windows": out}
