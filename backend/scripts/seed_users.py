"""Create the database tables, three DEMO accounts and a demo class (development only).
Run from the backend folder:   python scripts/seed_users.py
Change or delete these accounts before any real use."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.common import new_code  # noqa: E402
from app.db import Base, SessionLocal, engine  # noqa: E402
from app.models import Classroom, User  # noqa: E402
from app.security import hash_password  # noqa: E402

DEMO = [
    ("Demo Admin", "admin@boses.local", "admin12345", "admin"),
    ("Demo Teacher", "teacher@boses.local", "teacher12345", "teacher"),
    ("Demo Student", "student@boses.local", "student12345", "student"),
]

if not str(engine.url).startswith("sqlite"):
    raise SystemExit("seed_users.py creates accounts with well-known passwords, so it only runs against the local SQLite file. "
                     "Use create_admin.py on a real database.")
Base.metadata.create_all(engine)
db = SessionLocal()
for name, email, pw, role in DEMO:
    if db.query(User).filter_by(email=email).first():
        print("exists :", email)
        continue
    db.add(User(name=name, email=email, password_hash=hash_password(pw), role=role))
    print("created:", email, "/", pw, f"({role})")
db.commit()

teacher = db.query(User).filter_by(email="teacher@boses.local").first()
if teacher and not db.query(Classroom).filter_by(teacher_id=teacher.id).first():
    c = Classroom(teacher_id=teacher.id, name="Demo Class", subject="Database Management", code=new_code(db))
    db.add(c)
    db.commit()
    print("created demo class, join code:", c.code)
db.close()
