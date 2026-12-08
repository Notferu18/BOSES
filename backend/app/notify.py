"""Per-account notifications and the audit trail."""
from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import AuditLog, Notification, User


def notify(db: Session, user_ids, kind: str, text: str, link: str | None = None):
    for uid in set(user_ids):
        db.add(Notification(user_id=uid, kind=kind, text=text[:300], link=link))


def admin_ids(db: Session):
    return [i for (i,) in db.execute(select(User.id).where(User.role == "admin", User.is_active.is_(True)))]


def audit(db: Session, user, action: str, detail: str = ""):
    db.add(AuditLog(user_id=user.id if user else None, user_name=(user.name if user else "-")[:120],
                    action=action, detail=detail[:300]))
