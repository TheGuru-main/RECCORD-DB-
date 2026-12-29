"""School students: field rules and scope. No grid writes here."""

from __future__ import annotations

import re
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.worker_assignment import WorkerAssignment

ADMISSION_MAX = 32
NAME_MAX = 255
CLASS_MAX = 32
GUARDIAN_MAX = 255
NOTE_MAX = 2000


def clean_admission(value: str | None) -> str:
    v = re.sub(r"\s+", "", (value or "").strip()).upper()
    if not v:
        raise ValueError("admission number is required")
    if len(v) > ADMISSION_MAX:
        raise ValueError(f"admission number must be at most {ADMISSION_MAX} characters")
    if not re.fullmatch(r"[A-Z0-9/-]+", v):
        raise ValueError("admission number may use letters, digits, / and - only")
    return v


def clean_student_fields(
    *,
    full_name: str | None,
    class_code: str | None,
    date_of_birth: date | None = None,
    guardian_name: str | None = None,
    guardian_phone: str | None = None,
    note: str | None = None,
) -> dict:
    name = " ".join((full_name or "").split())
    if not name:
        raise ValueError("full name is required")
    if len(name) > NAME_MAX:
        raise ValueError(f"full name must be at most {NAME_MAX} characters")
    cls = " ".join((class_code or "").split()).upper()
    if not cls:
        raise ValueError("class is required")
    if len(cls) > CLASS_MAX:
        raise ValueError(f"class must be at most {CLASS_MAX} characters")
    if date_of_birth is not None and date_of_birth > date.today():
        raise ValueError("date of birth cannot be in the future")
    gname = " ".join((guardian_name or "").split()) or None
    gphone = re.sub(r"\s+", "", guardian_phone or "") or None
    if gphone and not gname:
        raise ValueError("guardian name is required with the guardian phone")
    if gname and not gphone:
        raise ValueError("guardian phone is required with the guardian name")
    if gname and len(gname) > GUARDIAN_MAX:
        raise ValueError(f"guardian name must be at most {GUARDIAN_MAX} characters")
    text = (note or "").strip() or None
    if text and len(text) > NOTE_MAX:
        raise ValueError(f"note must be at most {NOTE_MAX} characters")
    return {
        "full_name": name,
        "class_code": cls,
        "date_of_birth": date_of_birth,
        "guardian_name": gname,
        "guardian_phone": gphone,
        "note": text,
    }


def scope_codes(db: Session, principal) -> set[str] | None:
    """None means the whole school (the admin). A worker gets the classes assigned to them."""
    if principal.account_type == "organisation":
        return None
    if principal.account_type == "worker" and principal.user is not None:
        return set(
            db.scalars(
                select(WorkerAssignment.scope_code).where(
                    WorkerAssignment.user_id == principal.user.id,
                    WorkerAssignment.scope_kind == "class",
                )
            ).all()
        )
    raise PermissionError("students are for school workers and the school admin")


def can_see(codes: set[str] | None, student) -> bool:
    return codes is None or student.class_code in codes
