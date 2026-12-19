"""Classes (subjects) with join codes, like an LMS."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from .common import class_json, delete_session_files, is_enrolled, new_code, session_json, user_json
from .db import get_db
from .models import ClassSession, Classroom, Enrollment, User
from .notify import notify
from .security import current_user, rate_limited, require_role

router = APIRouter(prefix="/api/classes", tags=["classes"])


class NewClass(BaseModel):
    name: str
    subject: str = ""


class JoinBody(BaseModel):
    code: str


class EditClass(BaseModel):
    name: str | None = None
    subject: str | None = None
    is_open: bool | None = None
    regenerate_code: bool = False


def class_for_staff(db: Session, cid: int, user: User) -> Classroom:
    c = db.get(Classroom, cid)
    if c is None or (user.role == "teacher" and c.teacher_id != user.id):
        raise HTTPException(404, "Class not found")
    if user.role == "student":
        raise HTTPException(403, "You do not have permission for this action")
    return c


@router.post("")
def create_class(body: NewClass, user: User = Depends(require_role("teacher", "admin")),
                 db: Session = Depends(get_db)):
    name = body.name.strip()
    if not name:
        raise HTTPException(400, "Class name is required")
    c = Classroom(teacher_id=user.id, name=name[:160], subject=body.subject.strip()[:120] or None,
                  code=new_code(db))
    db.add(c)
    db.commit()
    return class_json(db, c, user)


@router.get("")
def list_classes(user: User = Depends(current_user), db: Session = Depends(get_db)):
    q = select(Classroom).order_by(Classroom.created_at.desc())
    if user.role == "teacher":
        q = q.where(Classroom.teacher_id == user.id)
    elif user.role == "student":
        q = q.join(Enrollment, Enrollment.classroom_id == Classroom.id).where(Enrollment.student_id == user.id)
    return [class_json(db, c, user) for c in db.scalars(q)]


@router.post("/join")
def join_class(body: JoinBody, user: User = Depends(require_role("student")),
               db: Session = Depends(get_db)):
    code = body.code.strip().upper().replace(" ", "")
    if rate_limited("join", user.id, 10, 600, count=False):
        raise HTTPException(429, "Too many wrong class codes. Wait a few minutes and try again.")
    c = db.scalar(select(Classroom).where(Classroom.code == code))
    if c is None or not c.is_open:
        rate_limited("join", user.id, 10, 600)
        raise HTTPException(404, "Invalid or closed class code")
    if not is_enrolled(db, c.id, user.id):
        db.add(Enrollment(classroom_id=c.id, student_id=user.id))
        notify(db, [c.teacher_id], "joined", f"{user.name} joined {c.name}", "nav:logs")
        db.commit()
    return class_json(db, c, user)


@router.get("/{cid}")
def get_class(cid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    c = db.get(Classroom, cid)
    if c is None:
        raise HTTPException(404, "Class not found")
    if user.role == "student" and not is_enrolled(db, cid, user.id):
        raise HTTPException(404, "Class not found")
    if user.role == "teacher" and c.teacher_id != user.id:
        raise HTTPException(404, "Class not found")
    d = class_json(db, c, user)
    q = select(ClassSession).where(ClassSession.classroom_id == cid).order_by(ClassSession.created_at.desc())
    if user.role != "admin":
        q = q.where(ClassSession.hidden_by_teacher.is_(False))
    if user.role == "student":
        q = q.where(ClassSession.status == "completed")
    d["sessions"] = [session_json(db, s, user) for s in db.scalars(q)]
    if user.role != "student":
        rows = db.execute(select(User, Enrollment.joined_at).join(Enrollment, Enrollment.student_id == User.id)
                          .where(Enrollment.classroom_id == cid).order_by(User.name)).all()
        d["students"] = [{**user_json(u), "joined_at": j.isoformat() + "Z"} for u, j in rows]
    return d


@router.patch("/{cid}")
def edit_class(cid: int, body: EditClass, user: User = Depends(require_role("teacher", "admin")),
               db: Session = Depends(get_db)):
    c = class_for_staff(db, cid, user)
    if body.name is not None and body.name.strip():
        c.name = body.name.strip()[:160]
    if body.subject is not None:
        c.subject = body.subject.strip()[:120] or None
    if body.is_open is not None:
        c.is_open = body.is_open
    if body.regenerate_code:
        c.code = new_code(db)
    db.commit()
    return class_json(db, c, user)


@router.post("/{cid}/leave")
def leave_class(cid: int, user: User = Depends(require_role("student")), db: Session = Depends(get_db)):
    e = db.scalar(select(Enrollment).where(Enrollment.classroom_id == cid, Enrollment.student_id == user.id))
    if e:
        db.delete(e)
        db.commit()
    return {"left": cid}


@router.delete("/{cid}/students/{student_id}")
def remove_student(cid: int, student_id: int, user: User = Depends(require_role("teacher", "admin")),
                   db: Session = Depends(get_db)):
    class_for_staff(db, cid, user)
    e = db.scalar(select(Enrollment).where(Enrollment.classroom_id == cid, Enrollment.student_id == student_id))
    if e:
        db.delete(e)
        db.commit()
    return {"removed": student_id}


@router.delete("/{cid}")
def delete_class(cid: int, force: bool = False, user: User = Depends(require_role("admin")),
                 db: Session = Depends(get_db)):
    c = db.get(Classroom, cid)
    if c is None:
        raise HTTPException(404, "Class not found")
    if c.sessions and not force:
        raise HTTPException(409, f"This class has {len(c.sessions)} session(s). Delete with force to remove them and their audio.")
    if any(s.status == "processing" for s in c.sessions):
        raise HTTPException(409, "A session is still processing")
    for s in c.sessions:
        delete_session_files(s)
    db.delete(c)
    db.commit()
    return {"deleted": cid}
