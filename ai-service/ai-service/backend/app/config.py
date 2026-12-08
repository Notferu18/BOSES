"""Settings. Values come from environment variables or an optional .env file
in the backend folder (never commit .env)."""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent          # the backend folder
FRONTEND_DIR = BASE_DIR.parent / "frontend"                  # the web pages


def _load_env_file():
    f = BASE_DIR / ".env"
    if not f.exists():
        return
    for line in f.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


_load_env_file()

# MySQL (Laragon):  mysql+pymysql://root:@127.0.0.1:3306/boses_db?charset=utf8mb4
# Quick start without MySQL, a local SQLite file is used:
DATABASE_URL = os.environ.get("DATABASE_URL", f"sqlite:///{(BASE_DIR / 'boses_dev.db').as_posix()}")
SECRET_KEY = os.environ.get("BOSES_SECRET", "dev-only-change-me-please-set-BOSES_SECRET-in-env-file")
TOKEN_HOURS = int(os.environ.get("BOSES_TOKEN_HOURS", "12"))

STORAGE_DIR = Path(os.environ.get("BOSES_STORAGE", BASE_DIR / "storage"))
RAW_DIR = STORAGE_DIR / "raw_audio"
PROCESSED_DIR = STORAGE_DIR / "processed"
for d in (RAW_DIR, PROCESSED_DIR):
    d.mkdir(parents=True, exist_ok=True)

ALLOWED_EXT = {".wav", ".mp3", ".m4a", ".webm", ".ogg", ".flac", ".aac", ".mp4"}
MAX_UPLOAD_MB = int(os.environ.get("BOSES_MAX_UPLOAD_MB", "600"))

# 1 = fake transcript (tests the whole flow without a GPU/model)
FAKE_AI = os.environ.get("BOSES_FAKE_AI", "0") == "1"
WHISPER_MODEL = os.environ.get("BOSES_WHISPER_MODEL", "openai/whisper-small")

# Speaker labeling (Teacher/Student). Empty = off. The service runs in WSL2 (see docs/SPEAKER.md).
SPEAKER_URL = os.environ.get("BOSES_SPEAKER_URL", "").rstrip("/")   # e.g. http://127.0.0.1:8002
SPEAKER_THRESHOLD = float(os.environ.get("BOSES_SPEAKER_THRESHOLD", "0.55"))  # cosine similarity; calibrate on real recordings

# 1 = students can read the full transcript (matches Table 3 in the manuscript). 0 = teacher/admin only.
STUDENT_TRANSCRIPT = os.environ.get("BOSES_STUDENT_TRANSCRIPT", "1") == "1"

# Sign-up. Students: "open" (anyone can create an account, then joins classes with a code) or "off".
# Teachers: "approval" (account waits until an administrator enables it), "open", or "off".
STUDENT_SIGNUP = os.environ.get("BOSES_STUDENT_SIGNUP", "open")
TEACHER_SIGNUP = os.environ.get("BOSES_TEACHER_SIGNUP", "approval")
PASSWORD_MIN = 6

CONSENT_DIR = STORAGE_DIR / "consents"
CONSENT_DIR.mkdir(parents=True, exist_ok=True)
MAX_CONSENT_MB = 10
