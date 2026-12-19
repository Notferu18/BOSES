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

## Tests, lint and database migrations

All commands run from `backend/` with the project's virtual environment.

```
pip install -r requirements-dev.txt
pytest tests -q            # ~30 s, no GPU/model, uses a throwaway SQLite database (never your real one)
ruff check app tests scripts migrations
```

Tests cover sign-up/login/rate limits, role checks, classes and join codes, uploads, text cleanup, and that the
migrations match the models. CI (`.github/workflows/ci.yml`) runs the same two commands on every push and pull request.

### Alembic migrations

The schema is versioned in `backend/migrations/`. The database address comes from `DATABASE_URL` in `backend/.env`,
the same as the app.

| Situation | Command |
|---|---|
| New empty database (e.g. fresh Supabase project) | `alembic upgrade head` |
| Existing database the app already created (your current `boses_dev.db` / Supabase) | `alembic stamp head` (once; marks it as up to date, changes nothing) |
| You changed a model in `app/models.py` | `alembic revision --autogenerate -m "what changed"`, read the new file in `migrations/versions/`, then `alembic upgrade head` |
| See where a database is | `alembic current` |

The app still creates missing tables itself at start-up. For Supabase / production set `BOSES_AUTO_CREATE_TABLES=0`
so tables only change through migrations. `tests/test_migrations.py` fails if a model changes without a migration.
