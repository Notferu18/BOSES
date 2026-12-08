"""Signed consent forms (PDF). Principal: admin. Teacher: the teacher. Parent/guardian: the teacher, per class.
Student acknowledgment: the student. Files stay on the server and are visible only to the owner, the
teacher of the class (parent forms) and administrators."""
import re
import secrets
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import CONSENT_DIR, MAX_CONSENT_MB
from .db import get_db
from .models import Classroom, ConsentForm, User
from .security import current_user

router = APIRouter(prefix="/api/consents", tags=["consent"])
KINDS = {"principal": "admin", "teacher": "teacher", "parent": "teacher", "student": "student"}
SINGLE = {"principal", "teacher", "student"}  # one file per person; uploading again replaces it


def form_json(db: Session, f: ConsentForm):
    up = db.get(User, f.uploader_id)
    c = db.get(Classroom, f.classroom_id) if f.classroom_id else None
    return {"id": f.id, "kind": f.kind, "label": f.label, "file_name": f.file_name, "size": f.size_bytes,
            "uploaded_at": f.uploaded_at.isoformat() + "Z", "uploader": up.name if up else "-",
            "uploader_id": f.uploader_id, "class_name": c.name if c else None, "classroom_id": f.classroom_id}


def _visible(db: Session, user: User):
    if user.role == "admin":
        return list(db.scalars(select(ConsentForm).order_by(ConsentForm.uploaded_at.desc())))
    return list(db.scalars(select(ConsentForm).where(ConsentForm.uploader_id == user.id)
                           .order_by(ConsentForm.uploaded_at.desc())))


def counts(db: Session):
    out = {k: 0 for k in KINDS}
    for (k,) in db.execute(select(ConsentForm.kind)):
        out[k] = out.get(k, 0) + 1
    return out


@router.get("")
def list_forms(user: User = Depends(current_user), db: Session = Depends(get_db)):
    forms = [form_json(db, f) for f in _visible(db, user)]
    need = [k for k, role in KINDS.items() if role == user.role]
    if user.role == "admin":
        need = ["principal"]
    return {"forms": forms, "can_upload": need, "counts": counts(db) if user.role == "admin" else None}


@router.post("")
def upload(kind: str = Form(...), label: str = Form(""), classroom_id: int | None = Form(None),
           file: UploadFile = File(...), user: User = Depends(current_user), db: Session = Depends(get_db)):
    if kind not in KINDS or KINDS[kind] != user.role:
        raise HTTPException(403, "You cannot upload this kind of form")
    if kind == "parent":
        c = db.get(Classroom, classroom_id) if classroom_id else None
        if c is None or c.teacher_id != user.id:
            raise HTTPException(400, "Choose one of your classes for a parent or guardian form")
        if not label.strip():
            raise HTTPException(400, "Write whose form this is (for example the student's name)")
    else:
        classroom_id = None
    head = file.file.read(5)
    if head != b"%PDF-":
        raise HTTPException(400, "Only PDF files are accepted")
    file.file.seek(0, 2)
    size = file.file.tell()
    file.file.seek(0)
    if size > MAX_CONSENT_MB * 1024 * 1024:
        raise HTTPException(413, f"The PDF is larger than {MAX_CONSENT_MB} MB")
    if size < 200:
        raise HTTPException(400, "The PDF looks empty")
    if kind in SINGLE:
        for old in db.scalars(select(ConsentForm).where(ConsentForm.kind == kind, ConsentForm.uploader_id == user.id)):
            Path(old.stored_path).unlink(missing_ok=True)
            db.delete(old)
    safe = re.sub(r"[^A-Za-z0-9._ -]", "_", Path(file.filename or "consent.pdf").name)[:120] or "consent.pdf"
    if not safe.lower().endswith(".pdf"):
        safe += ".pdf"
    dest = CONSENT_DIR / f"{kind}_{user.id}_{secrets.token_hex(6)}.pdf"
    with open(dest, "wb") as out:
        while chunk := file.file.read(1 << 20):
            out.write(chunk)
    f = ConsentForm(kind=kind, uploader_id=user.id, classroom_id=classroom_id, label=label.strip()[:160] or None,
                    file_name=safe, stored_path=str(dest), size_bytes=size)
    db.add(f)
    db.commit()
    return form_json(db, f)


def _get(db: Session, fid: int, user: User) -> ConsentForm:
    f = db.get(ConsentForm, fid)
    if f is None or (user.role != "admin" and f.uploader_id != user.id):
        raise HTTPException(404, "Form not found")
    return f


@router.get("/{fid}/file")
def download(fid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    f = _get(db, fid, user)
    if not Path(f.stored_path).exists():
        raise HTTPException(404, "The file is missing on the server")
    return FileResponse(f.stored_path, media_type="application/pdf", filename=f.file_name,
                        headers={"Content-Disposition": f'inline; filename="{f.file_name}"'})


@router.delete("/{fid}")
def remove(fid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    f = _get(db, fid, user)
    Path(f.stored_path).unlink(missing_ok=True)
    db.delete(f)
    db.commit()
    return {"deleted": fid}
