"""DELETE every table and recreate it (development only!).
Use after the data model changes:   python scripts/reset_db.py --yes
Recordings in storage/ are NOT deleted by this script."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.db import Base, engine  # noqa: E402
from app import models  # noqa: E402,F401

if "--yes" not in sys.argv:
    sys.exit("This erases ALL data in the database. Run again with --yes to continue.")
Base.metadata.drop_all(engine)
Base.metadata.create_all(engine)
print("Database reset. Now run: python scripts/seed_users.py")
