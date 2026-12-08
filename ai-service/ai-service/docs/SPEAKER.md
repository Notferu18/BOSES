# Speaker labeling (Teacher / Student) - setup

The main app (Windows) asks a small separate service (WSL2 + NVIDIA NeMo TitaNet-Large) which parts of the
audio sound like the teacher. Without it, BOSES still works; transcripts just show "Unlabeled".

## A. Try the screens first (no WSL, 2 minutes)
A stand-in service pretends to label speakers so you can see the whole flow.
    cd C:\BOSES\ai-service\speaker_service
    python -m uvicorn fake_server:app --port 8002
Add this line to `C:\BOSES\ai-service\backend\.env`, then restart the main server:
    BOSES_SPEAKER_URL=http://127.0.0.1:8002
Log in as teacher -> "Your voice profile" -> record 15+ seconds. Process a recording: segments get Teacher/Student/Mixed.
(The labels are fake in this mode. Stop it before the real setup.)

## B. Real setup (WSL2 + NeMo)
1. PowerShell (admin):  `wsl --install -d Ubuntu-22.04`  -> restart -> make a username/password.
2. In Ubuntu, check the GPU is visible:  `nvidia-smi`   (needs an up-to-date NVIDIA Windows driver; no Linux driver needed)
3. In Ubuntu:
       sudo apt update && sudo apt install -y python3-venv python3-pip ffmpeg libsndfile1 sox build-essential
       python3 -m venv ~/boses-spk && source ~/boses-spk/bin/activate
       pip install -U pip wheel Cython packaging
       pip install torch
       cd /mnt/c/BOSES/ai-service/speaker_service
       pip install -r requirements.txt
       pip install "nemo_toolkit[asr]"        # big download, can take 10+ minutes
4. Check the model downloads:
       python -c "from nemo.collections.asr.models import EncDecSpeakerLabelModel as M; M.from_pretrained('titanet_large'); print('ok')"
5. Run it (leave this window open):
       uvicorn server:app --host 127.0.0.1 --port 8002
6. Windows `.env`:  `BOSES_SPEAKER_URL=http://127.0.0.1:8002`  (restart the main server).
   WSL2 forwards localhost, so Windows can reach it.

## C. Calibrate (important)
`BOSES_SPEAKER_THRESHOLD` (default 0.55) is a starting guess. Record a real class (teacher + students), look at the
labels, and raise it if students are labelled Teacher, lower it if the teacher is labelled Student.
Report accuracy only after checking against hand-labelled recordings.

## Notes
- Labels are per 30 s transcript segment: Teacher / Student / Mixed (both speak in that window) / Unlabeled.
  Whisper segments are coarse; finer labels need word timestamps (later).
- Voice profile = numbers only. The enrolment recording is deleted after the profile is made. A voice profile is
  personal data (RA 10173): get the teacher's consent and say so in the manuscript.
- All students are labelled "Student"; the system does not tell individual students apart.
