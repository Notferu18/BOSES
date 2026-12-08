# BOSES backend (API + web app)

Run from `C:\BOSES\ai-service\backend` with the venv active:

    python -m pip install -r requirements.txt
    python scripts/seed_users.py                 # demo teacher + student
    python scripts/create_admin.py               # your real admin account
    python -m uvicorn app.main:app --host 127.0.0.1 --port 8001 --reload

Open http://127.0.0.1:8001 . The backend also serves the `frontend` folder.

Settings live in `backend\.env` (copy `.env.example`). Useful switches:

| Setting | Meaning |
|---|---|
| BOSES_FAKE_AI=0/1 | 1 = fake transcript (test the flow without the model) |
| BOSES_STUDENT_SIGNUP=open/off | students can create their own account |
| BOSES_TEACHER_SIGNUP=approval/open/off | teacher sign-up waits for admin approval (default) |
| BOSES_STUDENT_TRANSCRIPT=1/0 | 1 = students see the full transcript |
| SPEAKER_URL | e.g. http://127.0.0.1:8002 to turn on Teacher/Student labels |
