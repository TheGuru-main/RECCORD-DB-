"""Who may see which grid entries. Applied on the server before any entry is loaded.

None means the whole grid of that account (admin, or a regular user's own grid).
A set means only these placement ids (object ids) are visible.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.object import ObjectRecord
from app.models.student import Student
from app.services.student_service import scope_codes
from app.services.worker_tools_service import worker_has_tool


def visible_placement_ids(db: Session, principal) -> set[str] | None:
    if principal.account_type == "regular" and principal.user is not None:
        return None
    if principal.account_type == "organisation" and principal.organisation is not None:
        return None
    if principal.account_type != "worker" or principal.organisation is None or principal.user is None:
        return set()
    if worker_has_tool(db, principal.user.id, "lookup_org"):
        return None
    org_id = principal.organisation.id
    codes = scope_codes(db, principal) or set()
    student_ids: set[str] = set()
    if codes:
        student_ids = {
            str(x)
            for x in db.scalars(
                select(Student.object_id).where(
                    Student.organisation_id == org_id,
                    Student.class_code.in_(sorted(codes)),
                )
            ).all()
        }
    own_ids = {
        str(x)
        for x in db.scalars(
            select(ObjectRecord.id).where(
                ObjectRecord.organisation_id == org_id,
                ObjectRecord.author_user_id == principal.user.id,
            )
        ).all()
    }
    return student_ids | own_ids
