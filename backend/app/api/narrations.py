"""Authenticated narration API routes."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.authentication import (
    AuthenticatedPrincipal,
    get_current_principal,
)
from app.core.database import get_db
from app.schemas.narration import NarrationCreate, NarrationRead
from app.schemas.narration_api import NarrationCreateRequest
from app.services.narration_service import (
    create_narration,
    get_narration,
)
from app.services.object_service import get_object


router = APIRouter(prefix="/narrations", tags=["narrations"])


def _require_account_context(
    principal: AuthenticatedPrincipal,
) -> tuple[uuid.UUID | None, uuid.UUID | None]:
    """Ownership context: regular owns personal; org admin and worker use organisation."""

    if principal.account_type == "regular" and principal.user is not None:
        return principal.user.id, None

    if (
        principal.account_type in ("organisation", "worker")
        and principal.organisation is not None
    ):
        return None, principal.organisation.id

    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Narration access is not enabled for this account role",
    )


@router.post(
    "",
    response_model=NarrationRead,
    status_code=status.HTTP_201_CREATED,
)
def create_narration_endpoint(
    payload: NarrationCreateRequest,
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
) -> NarrationRead:
    """Create a narration on an object in the account's grid/org."""

    owner_user_id, organisation_id = _require_account_context(principal)

    object_record = get_object(
        db,
        object_id=payload.object_id,
        owner_user_id=owner_user_id,
        organisation_id=organisation_id,
    )

    if object_record is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Object not found",
        )

    data = NarrationCreate(
        object_id=object_record.id,
        content=payload.content,
        owner_user_id=owner_user_id,
        organisation_id=organisation_id,
    )

    try:
        record = create_narration(db, data=data)
        db.commit()
        db.refresh(record)
        return record
    except Exception:
        db.rollback()
        raise


@router.get(
    "/{narration_id}",
    response_model=NarrationRead,
)
def get_narration_endpoint(
    narration_id: uuid.UUID,
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
) -> NarrationRead:
    owner_user_id, organisation_id = _require_account_context(principal)

    record = get_narration(
        db,
        narration_id=narration_id,
        owner_user_id=owner_user_id,
        organisation_id=organisation_id,
    )

    if record is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Narration not found",
        )

    return record


@router.get("/by-object/{object_id}")
def list_narrations_for_object(
    object_id: uuid.UUID,
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
):
    from sqlalchemy import select
    from app.models.narration import Narration

    owner_user_id, organisation_id = _require_account_context(principal)
    stmt = select(Narration).where(Narration.object_id == object_id)
    if owner_user_id is not None:
        stmt = stmt.where(Narration.owner_user_id == owner_user_id)
    else:
        stmt = stmt.where(Narration.organisation_id == organisation_id)
    rows = list(db.scalars(stmt))
    return {
        "narrations": [
            {
                "id": str(n.id),
                "object_id": str(n.object_id),
                "content": n.content,
                "created_at": str(n.created_at) if n.created_at else None,
            }
            for n in rows
        ]
    }
