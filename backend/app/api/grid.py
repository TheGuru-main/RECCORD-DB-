"""Per-tenant grid read API."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel

from app.core.authentication import AuthenticatedPrincipal, get_current_principal
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.grid_face import FACE_PRESETS
from app.services import grid_face_service
from app.services.grid_service import GridRuleError, _tenant_prefix, get_tenant_grid_meta, set_access_rule
from app.services.lookup_service import run_lookup
from app.core.lookup import MODES

router = APIRouter(prefix="/grid", tags=["grid"])


@router.get("")
def get_my_grid(
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: Session = Depends(get_db),
):
    from app.services.grid_scope import visible_placement_ids
    if principal.account_type == "regular" and principal.user is not None:
        return get_tenant_grid_meta(kind="regular", tenant_id=str(principal.user.id), visible=None)
    if principal.account_type in ("organisation", "worker") and principal.organisation is not None:
        visible = visible_placement_ids(db, principal)
        return get_tenant_grid_meta(
            kind="organisation",
            tenant_id=str(principal.organisation.id),
            visible=visible,
        )
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="No tenant grid for this account",
    )


class AccessRuleChange(BaseModel):
    access_rule: str


@router.patch("/access-rule")
def change_access_rule(
    payload: AccessRuleChange,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
):
    """Admin exception to locking. An org admin changes the org grid; a regular user changes their own."""
    if principal.account_type == "organisation" and principal.organisation is not None:
        kind, tenant_id = "organisation", str(principal.organisation.id)
    elif principal.account_type == "regular" and principal.user is not None:
        kind, tenant_id = "regular", str(principal.user.id)
    else:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only an admin can change the access rule",
        )
    try:
        return set_access_rule(kind=kind, tenant_id=tenant_id, access_rule=payload.access_rule)
    except GridRuleError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc


class FaceChange(BaseModel):
    face_cols: int | None = None
    face_rows: int | None = None
    nickname: str | None = None


def _tenant_for(principal: AuthenticatedPrincipal):
    if principal.account_type == "regular" and principal.user is not None:
        return "regular", principal.user.id, True
    if principal.account_type == "organisation" and principal.organisation is not None:
        return "organisation", principal.organisation.id, True
    if principal.account_type == "worker" and principal.organisation is not None:
        return "organisation", principal.organisation.id, False
    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="No tenant grid for this account")


@router.get("/faces")
def get_grid_faces(
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: Session = Depends(get_db),
):
    kind, tenant_id, _owner = _tenant_for(principal)
    inst = grid_face_service.instance_for(db, kind=kind, tenant_id=tenant_id)
    faces = grid_face_service.get_faces(db, instance_id=inst.id)
    db.commit()
    return {"presets": [list(p) for p in FACE_PRESETS], "faces": faces}


@router.put("/faces/{slot}")
def put_grid_face(
    slot: str,
    payload: FaceChange,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: Session = Depends(get_db),
):
    kind, tenant_id, owner = _tenant_for(principal)
    if not owner:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only the owner can change grid faces")
    inst = grid_face_service.instance_for(db, kind=kind, tenant_id=tenant_id)
    try:
        grid_face_service.set_face(
            db,
            instance_id=inst.id,
            slot=slot,
            face_cols=payload.face_cols,
            face_rows=payload.face_rows,
            nickname=payload.nickname,
        )
        db.commit()
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"faces": grid_face_service.get_faces(db, instance_id=inst.id)}


@router.get("/lookup")
def grid_lookup(
    q: str,
    mode: str = "exact",
    language: str | None = None,
    face: str | None = None,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: Session = Depends(get_db),
):
    query = " ".join(q.split())
    if not query or len(query) > 120:
        raise HTTPException(status_code=400, detail="query must be 1 to 120 characters")
    if mode not in MODES:
        raise HTTPException(status_code=400, detail="mode must be exact, prefix or fuzzy")
    face_pair = None
    if face:
        try:
            cols, rows = (int(x) for x in face.lower().split("x"))
        except ValueError:
            raise HTTPException(status_code=400, detail="face must look like 5x12") from None
        if (cols, rows) not in FACE_PRESETS:
            raise HTTPException(status_code=400, detail="face must be one of the presets")
        face_pair = (cols, rows)
    kind, tenant_id, _owner = _tenant_for(principal)
    tenant_key = _tenant_prefix(kind, str(tenant_id))
    from app.services.grid_scope import visible_placement_ids
    visible = visible_placement_ids(db, principal)
    return run_lookup(
        db,
        tenant_key=tenant_key,
        visible_placements=visible,
        query=query,
        language=language,
        mode=mode,
        face=face_pair,
    )


@router.post("/lookup/reindex")
def reindex_lookup(
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: Session = Depends(get_db),
):
    from sqlalchemy import select as _select
    from app.models.object import ObjectRecord
    from app.services.grid_face_service import instance_for
    from app.services.word_index_service import reindex_owner

    kind, tenant_id, owner = _tenant_for(principal)
    if not owner:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only the owner can rebuild the index")
    inst = instance_for(db, kind=kind, tenant_id=tenant_id)
    if kind == "regular":
        rows = db.scalars(_select(ObjectRecord).where(ObjectRecord.owner_user_id == tenant_id)).all()
    else:
        rows = db.scalars(_select(ObjectRecord).where(ObjectRecord.organisation_id == tenant_id)).all()
    n = reindex_owner(db, inst.id, rows)
    db.commit()
    return {"reindexed": n}


@router.get("/views")
def grid_views(principal: AuthenticatedPrincipal = Depends(get_current_principal)):
    from app.core.grid_to_scope import views_for
    return {"views": views_for(principal.account_type)}


def _grid_target(principal, db):
    from app.services.grid_scope import visible_placement_ids
    if principal.account_type == "regular" and principal.user is not None:
        return "regular", str(principal.user.id), None
    if principal.account_type in ("organisation", "worker") and principal.organisation is not None:
        return "organisation", str(principal.organisation.id), visible_placement_ids(db, principal)
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="No tenant grid for this account",
    )


@router.get("/summary")
def grid_summary(
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: Session = Depends(get_db),
):
    from app.services.grid_service import get_grid_summary
    kind, tenant_id, visible = _grid_target(principal, db)
    return get_grid_summary(kind=kind, tenant_id=tenant_id, visible=visible)


@router.get("/cells")
def grid_cells(
    idx: str,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: Session = Depends(get_db),
):
    from app.services.grid_service import GRID_COLS, GRID_ROWS, get_grid_cells
    try:
        idxs = sorted({int(x) for x in idx.split(",") if x.strip()})
    except ValueError:
        raise HTTPException(status_code=400, detail="idx must be a list of cell numbers")
    if not idxs or len(idxs) > 200:
        raise HTTPException(status_code=400, detail="request between 1 and 200 cells")
    if idxs[0] < 0 or idxs[-1] >= GRID_ROWS * GRID_COLS:
        raise HTTPException(status_code=400, detail="cell number is outside the grid")
    kind, tenant_id, visible = _grid_target(principal, db)
    return get_grid_cells(kind=kind, tenant_id=tenant_id, idxs=idxs, visible=visible)
