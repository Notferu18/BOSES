"""Check the database connection and that every BOSES table can be created on it. Changes nothing.

    cd backend
    python scripts/check_db.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import inspect, text                      # noqa: E402
from sqlalchemy.engine import make_url                    # noqa: E402
from sqlalchemy.schema import CreateTable                 # noqa: E402

from app import models                                    # noqa: E402,F401  (registers the tables)
from app.config import DATABASE_URL                       # noqa: E402
from app.db import Base, engine                           # noqa: E402

url = make_url(DATABASE_URL)
print(f"Database : {url.get_backend_name()} @ {url.host or url.database}  (password hidden)")

# 1. the tables this app defines can be written for this database type (no connection needed)
for t in Base.metadata.sorted_tables:
    str(CreateTable(t).compile(dialect=engine.dialect))
print(f"Schema   : OK, {len(Base.metadata.sorted_tables)} tables compile for {engine.dialect.name}")

# 2. a real connection
try:
    with engine.connect() as c:
        c.execute(text("SELECT 1"))
        have = set(inspect(c).get_table_names())
except Exception as e:
    print("Connection FAILED:", type(e).__name__, str(e).strip().splitlines()[0][:300])
    sys.exit(1)
want = {t.name for t in Base.metadata.sorted_tables}
print("Connected: OK")
print(f"Tables   : {len(want & have)} of {len(want)} exist" + ("" if want <= have else "  (the rest are created when the server starts)"))
