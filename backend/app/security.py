import hashlib
import hmac
import os
import time
from collections import defaultdict
from datetime import datetime, timedelta, timezone

import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from .config import PASSWORD_MAX, PASSWORD_MIN, SECRET_KEY, TOKEN_HOURS
from .db import get_db
from .models import User

_ITER = 600_000
bearer = HTTPBearer(auto_error=False)


def hash_password(pw: str) -> str:
    salt = os.urandom(16)
    h = hashlib.pbkdf2_hmac("sha256", pw.encode(), salt, _ITER)
    return f"pbkdf2${_ITER}${salt.hex()}${h.hex()}"


def check_password_policy(pw: str, label: str = "Password"):
    if len(pw) < PASSWORD_MIN:
        raise HTTPException(400, f"{label} must be at least {PASSWORD_MIN} characters")
    if len(pw) > PASSWORD_MAX:
        raise HTTPException(400, f"{label} must be at most {PASSWORD_MAX} characters")


def needs_rehash(stored: str) -> bool:
    try:
        return int(stored.split("$")[1]) < _ITER
    except Exception:
        return False


_DUMMY = None


def burn_password_check(pw: str):
    """Same work as a real check, so a missing account takes as long as a wrong password."""
    global _DUMMY
    if _DUMMY is None:
        _DUMMY = hash_password("not-a-real-password")
    verify_password(pw, _DUMMY)


# --- small in-memory rate limiter (one server process) ---
_hits: dict = defaultdict(list)


def rate_limited(bucket: str, key, limit: int, window: int, count: bool = True) -> bool:
    """True when `key` already used `limit` attempts in the last `window` seconds. Records this attempt when count=True."""
    now = time.time()
    k = (bucket, key)
    recent = [t for t in _hits[k] if now - t < window]
    if len(_hits) > 20000:            # keep memory bounded: drop idle keys
        for kk in [kk for kk, v in _hits.items() if not v or now - v[-1] > 3600]:
            _hits.pop(kk, None)
    if len(recent) >= limit:
        _hits[k] = recent
        return True
    if count:
        recent.append(now)
    _hits[k] = recent
    return False


def verify_password(pw: str, stored: str) -> bool:
    if len(pw) > PASSWORD_MAX:
        return False
    try:
        _, it, salt, h = stored.split("$")
        calc = hashlib.pbkdf2_hmac("sha256", pw.encode(), bytes.fromhex(salt), int(it))
        return hmac.compare_digest(calc.hex(), h)
    except Exception:
        return False


def _pv(user: User) -> str:
    """Fingerprint of the current password hash: a password change or reset invalidates older tokens."""
    return hmac.new(SECRET_KEY.encode(), user.password_hash.encode(), hashlib.sha256).hexdigest()[:16]


def make_token(user: User) -> str:
    exp = datetime.now(timezone.utc) + timedelta(hours=TOKEN_HOURS)
    return jwt.encode({"sub": str(user.id), "role": user.role, "pv": _pv(user), "exp": exp}, SECRET_KEY, algorithm="HS256")


def current_user(cred: HTTPAuthorizationCredentials | None = Depends(bearer),
                 db: Session = Depends(get_db)) -> User:
    if cred is None:
        raise HTTPException(401, "Not logged in")
    try:
        data = jwt.decode(cred.credentials, SECRET_KEY, algorithms=["HS256"])
        user = db.get(User, int(data["sub"]))
        if user is not None and not hmac.compare_digest(str(data.get("pv", "")), _pv(user)):
            raise ValueError("password changed")
    except Exception:
        raise HTTPException(401, "Session expired, please log in again")
    if user is None:
        raise HTTPException(401, "Account not found")
    if not user.is_active:
        raise HTTPException(403, "This account is disabled")
    return user


def require_role(*roles: str):
    def dep(user: User = Depends(current_user)) -> User:
        if user.role not in roles:
            raise HTTPException(403, "You do not have permission for this action")
        return user
    return dep
