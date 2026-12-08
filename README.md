# BOSES

Classroom speech transcription and discussion summary system (Bisaya / Tagalog / English).

```
ai-service/
├─ backend/          API + database + admin scripts   (Python, FastAPI)
│  ├─ app/           the server code
│  ├─ scripts/       seed_users, create_admin, reset_db, check_noise, check_spelling
│  ├─ tools/         Node helpers for Bisaya spelling (cebuano-stemmer)
│  ├─ dictionary/    Bisaya root words + ignore list
│  └─ .env, boses_dev.db, storage/   (your settings, database, recordings)
├─ frontend/         what the browser shows  (index.html, css/, js/)
├─ ml/               model research: dataset/, models/, outputs/, scripts/ (WER, Whisper tests)
├─ speaker_service/  Teacher/Student voice service (runs in WSL2)
├─ docs/             BACKEND.md, SPEAKER.md
└─ start_backend.bat, start_fake_speaker.bat
```

## Start the system
1. Double-click `start_backend.bat` (or in a terminal: `cd backend` then `python -m uvicorn app.main:app --host 127.0.0.1 --port 8001 --reload`).
2. Open http://127.0.0.1:8001
3. Optional, for Teacher/Student labels: `start_fake_speaker.bat` (testing) or the real WSL service in `docs/SPEAKER.md`.

ML experiments: `cd ml` first, then e.g. `python scripts/evaluate_wer.py --split test`.
