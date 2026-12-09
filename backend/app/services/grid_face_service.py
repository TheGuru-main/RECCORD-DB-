"""Grid faces per instance. Display only: placement and lookup use the full logical grid."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.grid_face import validate_face_choice
from app.models.grid_face import GridFace


def instance_for(db: Session, *, kind: str, tenant_id: object):
    from app.services.grid_service import _ensure_instance, _tenant_prefix

    prefix = _tenant_prefix(kind, str(tenant_id))
    return _ensure_instance(db, kind=kind, tenant_id=str(tenant_id), prefix=prefix, rule=None)


def _face_dict(row: GridFace) -> dict:
    return {"face_cols": row.face_cols, "face_rows": row.face_rows, "nickname": row.nickname}


def get_faces(db: Session, *, instance_id: object) -> dict:
    rows = db.scalars(select(GridFace).where(GridFace.instance_id == instance_id)).all()
    out = {"home": None, "second": None}
    for row in rows:
        out[row.slot] = _face_dict(row)
    return out


def set_face(db: Session, *, instance_id: object, slot: str, face_cols, face_rows, nickname) -> None:
    value = validate_face_choice(slot, face_cols, face_rows, nickname)
    row = db.scalar(select(GridFace).where(GridFace.instance_id == instance_id, GridFace.slot == slot))
    if value is None:
        if row is not None:
            db.delete(row)
        return
    cols, rows_, nick = value
    if row is None:
        row = GridFace(instance_id=instance_id, slot=slot)
        db.add(row)
    row.face_cols = cols
    row.face_rows = rows_
    row.nickname = nick
    row.updated_at = datetime.now(timezone.utc)
