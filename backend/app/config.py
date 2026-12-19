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
# Supabase / Postgres:  postgresql://postgres.<project-ref>:<password>@<pooler-host>:5432/postgres
#   (a plain postgres:// or postgresql:// address is fine, it is switched to the psycopg2 driver below)
DATABASE_URL = os.environ.get("DATABASE_URL", f"sqlite:///{(BASE_DIR / 'boses_dev.db').as_posix()}")
if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = "postgresql+psycopg2://" + DATABASE_URL[len("postgres://"):]
elif DATABASE_URL.startswith("postgresql://"):
    DATABASE_URL = "postgresql+psycopg2://" + DATABASE_URL[len("postgresql://"):]
_KNOWN_SECRETS = {"dev-only-change-me-please-set-BOSES_SECRET-in-env-file", "change-this-to-a-long-random-string"}
SECRET_KEY = os.environ.get("BOSES_SECRET", "")
if len(SECRET_KEY) < 32 or SECRET_KEY in _KNOWN_SECRETS:
    raise SystemExit("BOSES_SECRET is missing, too short (32+ characters) or still the example value. Set a long random value in "
                     "backend/.env, for example: python -c \"import secrets; print(secrets.token_urlsafe(48))\"")
TOKEN_HOURS = int(os.environ.get("BOSES_TOKEN_HOURS", "12"))

# 1 (default) = the app creates missing tables itself at start-up (easy local use).
# 0 = tables come only from Alembic: run `alembic upgrade head` (see docs/BACKEND.md). Use 0 on Supabase / production.
AUTO_CREATE_TABLES = os.environ.get("BOSES_AUTO_CREATE_TABLES", "1") == "1"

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
PASSWORD_MIN = 8
PASSWORD_MAX = 128

CONSENT_DIR = STORAGE_DIR / "consents"
CONSENT_DIR.mkdir(parents=True, exist_ok=True)
MAX_CONSENT_MB = 10

# Sign-up accepts only well-known mail providers (plus any school domains listed in BOSES_EXTRA_EMAIL_DOMAINS,
# comma separated, e.g. deped.gov.ph,umindanao.edu.ph). Administrators can still add any address by hand.
EMAIL_DOMAINS = set("""gmail.com googlemail.com yahoo.com yahoo.com.ph ymail.com rocketmail.com outlook.com outlook.ph hotmail.com
hotmail.com.ph live.com msn.com icloud.com me.com mac.com proton.me protonmail.com pm.me zoho.com zohomail.com aol.com
tuta.com tutanota.com tutamail.com tuta.io tutanota.de keemail.me gmx.com gmx.net gmx.us mail.com email.com yandex.com
yandex.ru ya.ru""".split())
EMAIL_DOMAINS |= {d.strip().lower() for d in os.environ.get("BOSES_EXTRA_EMAIL_DOMAINS", "").split(",") if d.strip()}

# Email (needed for sign-up verification codes and "Forgot password"). Example for Gmail:
#   BOSES_SMTP_HOST=smtp.gmail.com  BOSES_SMTP_PORT=587  BOSES_SMTP_USER=you@gmail.com
#   BOSES_SMTP_PASSWORD=<16-character Google App Password>   BOSES_SMTP_SECURITY=starttls
SMTP_HOST = os.environ.get("BOSES_SMTP_HOST", "")
SMTP_PORT = int(os.environ.get("BOSES_SMTP_PORT", "587"))
SMTP_USER = os.environ.get("BOSES_SMTP_USER", "")
SMTP_PASSWORD = os.environ.get("BOSES_SMTP_PASSWORD", "")
SMTP_FROM = os.environ.get("BOSES_SMTP_FROM", "") or SMTP_USER
SMTP_SECURITY = os.environ.get("BOSES_SMTP_SECURITY", "starttls")  # starttls | ssl | none
# auto = verify by email when SMTP is set up; on = always (fails if no SMTP); off = never; dev = print the code in the server window
EMAIL_VERIFY = os.environ.get("BOSES_EMAIL_VERIFY", "auto").lower()
if EMAIL_VERIFY == "dev":
    print("WARNING: BOSES_EMAIL_VERIFY=dev prints verification codes in this window. Use it for local testing only.", flush=True)
CODE_MINUTES = 15

# Noise cleanup applied to the audio that goes to Whisper: off | light | strong (teachers can also pick per recording)
CLEAN_AUDIO = os.environ.get("BOSES_CLEAN_AUDIO", "light").lower()
# Drop long runs of words the speech engine was unsure about (text it invented over murmur/noise). 0 turns it off.
DROP_UNSURE = os.environ.get("BOSES_DROP_UNSURE", "1") == "1"
UNSURE_BELOW = float(os.environ.get("BOSES_UNSURE_BELOW", "0.4"))
UNSURE_RUN = int(os.environ.get("BOSES_UNSURE_RUN", "4"))

# Speech engine: whisper (default) | ceb (only the Cebuano CTC model) | hybrid (Whisper + Cebuano model, picked per 30 s window)
ASR_ENGINE = os.environ.get("BOSES_ASR_ENGINE", "whisper").lower()
CEB_MODEL_DIR = os.environ.get("BOSES_CEB_MODEL", str(Path(__file__).resolve().parent.parent / "models" / "final-model-v2"))

# Local language model for the overview, keywords and flashcards (runs on your PC through Ollama, https://ollama.com).
# auto = use it when Ollama is running, otherwise fall back to the built-in rules; off = never use it.
LLM_MODE = os.environ.get("BOSES_LLM", "auto").lower()
LLM_URL = os.environ.get("BOSES_LLM_URL", "http://127.0.0.1:11434").rstrip("/")
LLM_MODEL = os.environ.get("BOSES_LLM_MODEL", "gemma3:4b")
LLM_TIMEOUT = int(os.environ.get("BOSES_LLM_TIMEOUT", "600"))

# Router engine (BOSES_ASR_ENGINE=router): the main Whisper model (BOSES_WHISPER_MODEL) transcribes everything, then a Cebuano
# model re-reads only the pieces that sound Bisaya. Models load one at a time, so a 6 GB GPU is enough.
#   BOSES_CEB_ENGINE=ctc      -> the CTC model in BOSES_CEB_MODEL (your friend's final-model-v2)
#   BOSES_CEB_ENGINE=whisper  -> a Whisper-style Cebuano model, e.g. BOSES_CEB_WHISPER_MODEL=BuzzASR/cebuano
CEB_ENGINE = os.environ.get("BOSES_CEB_ENGINE", "ctc").lower()
CEB_WHISPER_MODEL = os.environ.get("BOSES_CEB_WHISPER_MODEL", "BuzzASR/cebuano")
