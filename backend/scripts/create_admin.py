"""Create (or reset) a REAL administrator account. You type the password; it is never shown or stored in plain text.
Run from the backend folder (venv active):
    python scripts/create_admin.py
Add --disable-demo to also switch off the demo admin (admin@boses.local), recommended once your real admin works."""
import argparse
import getpass
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.db import Base, SessionLocal, engine  # noqa: E402
from app.models import User  # noqa: E402
from app.security import hash_password  # noqa: E402


def ask_password(prompt):
    """Typed characters show as * (Windows). Elsewhere it falls back to fully hidden input."""
    if os.name != "nt":
        return getpass.getpass(prompt)
    import msvcrt
    sys.stdout.write(prompt)
    sys.stdout.flush()
    chars = []
    while True:
        c = msvcrt.getwch()
        if c in ("\r", "\n"):
            sys.stdout.write("\n")
            return "".join(chars)
        if c == "\x03":
            raise KeyboardInterrupt
        if c in ("\x00", "\xe0"):  # arrow/function key: ignore its second code
            msvcrt.getwch()
        elif c == "\b":
            if chars:
                chars.pop()
                sys.stdout.write("\b \b")
        else:
            chars.append(c)
            sys.stdout.write("*")
        sys.stdout.flush()


def upsert_admin(db, name, email, password):
    email = email.strip().lower()
    if not 8 <= len(password) <= 128:
        raise ValueError("Password must be 8 to 128 characters.")
    u = db.query(User).filter_by(email=email).first()
    if u is None:
        u = User(name=name.strip(), email=email, password_hash=hash_password(password), role="admin")
        db.add(u)
        state = "created"
    else:
        u.name, u.password_hash, u.role, u.is_active = name.strip() or u.name, hash_password(password), "admin", True
        state = "updated (password reset, role set to admin)"
    db.commit()
    return state


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--disable-demo", action="store_true", help="deactivate admin@boses.local")
    a = ap.parse_args()
    Base.metadata.create_all(engine)
    name = input("Admin name: ").strip()
    email = input("Admin email (used to log in): ").strip()
    pw = ask_password("Password (8+ characters): ")
    if pw != ask_password("Type it again: "):
        sys.exit("Passwords do not match. Nothing was changed.")
    db = SessionLocal()
    try:
        print(f"{email}: {upsert_admin(db, name, email, pw)}")
    except ValueError as e:
        sys.exit(str(e))
    if a.disable_demo and email.lower() != "admin@boses.local":
        d = db.query(User).filter_by(email="admin@boses.local").first()
        if d:
            d.is_active = False
            db.commit()
            print("demo admin disabled")
    db.close()
    print("Done. Log in at the BOSES page with this email and password.")
