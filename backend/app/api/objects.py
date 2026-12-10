"""Authenticated object API routes."""

from __future__ import annotations

import logging
import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.authentication import AuthenticatedPrincipal, get_current_principal
from app.core.database import get_db
from app.core.identity import require_phone_uid
from app.schemas.object import ObjectCreate, ObjectRead
from app.services.grid_service import GridRuleError, write_object_placement
from app.services.object_service import create_object, get_object

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/objects", tags=["objects"])


class ObjectCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    description: str | None = None
    language: str | None = "en"


def _require_account_context(
    principal: AuthenticatedPrincipal,
) -> tuple[uuid.UUID | None, uuid.UUID | None]:
    if principal.account_type == "regular" and principal.user is not None:
        return principal.user.id, None
    if principal.account_type in ("organisation", "worker") and principal.organisation is not None:
        return None, principal.organisation.id
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Object access is not enabled for this account role",
    )


@router.post("", response_model=ObjectRead, status_code=status.HTTP_201_CREATED)
def create_object_endpoint(
    payload: ObjectCreateRequest,
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
) -> ObjectRead:
    owner_user_id, organisation_id = _require_account_context(principal)
    data = ObjectCreate(
        name=payload.name,
        status="active",
        owner_user_id=owner_user_id,
        organisation_id=organisation_id,
    )
    try:
        record = create_object(db, data=data)
        db.flush()
    except Exception:
        db.rollback()
        raise

    lang = (payload.language or "en").strip() or "en"
    try:
        if principal.account_type == "regular" and principal.user is not None:
            phone = require_phone_uid(principal.user.phone, field="phone")
            write_object_placement(
                kind="regular",
                session=db,
                tenant_id=str(principal.user.id),
                account_phone_uid=phone,
                object_id=str(record.id),
                object_name=record.name,
                description=payload.description,
                language=lang,
            )
        elif principal.organisation is not None:
            # organisation admin and worker → org phone only (org grid fixed)
            phone = require_phone_uid(principal.organisation.phone, field="phone")
            write_object_placement(
                kind="organisation",
                session=db,
                tenant_id=str(principal.organisation.id),
                account_phone_uid=phone,
                object_id=str(record.id),
                object_name=record.name,
                description=payload.description,
                language=lang,
            )
        if principal.account_type == "worker" and principal.organisation is not None:
            from app.services.notification_service import notify
            from app.models.user import User
            from sqlalchemy import select as _select
            org_id = principal.organisation.id
            workers = db.scalars(_select(User.id).where(User.organisation_id == org_id,
                                                        User.account_type == "worker",
                                                        User.status != "pending")).all()
            recipients = [f"org:{org_id}"] + [f"user:{w}" for w in workers
                                              if principal.user is None or w != principal.user.id]
            notify(db, recipients=recipients, kind="commit",
                   params={"who": principal.user.name if principal.user else "A worker", "name": "a record"})
        db.commit()
    except GridRuleError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc
    except Exception as exc:
        db.rollback()
        logger.exception("grid placement failed: %s", exc)
        raise HTTPException(status_code=503, detail="Could not place the record. Please try again.") from exc

    return record


@router.get("/{object_id}", response_model=ObjectRead)
def get_object_endpoint(
    object_id: uuid.UUID,
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
) -> ObjectRead:
    owner_user_id, organisation_id = _require_account_context(principal)
    record = get_object(
        db,
        object_id=object_id,
        owner_user_id=owner_user_id,
        organisation_id=organisation_id,
    )
    if record is None:
        raise HTTPException(status_code=404, detail="Object not found")
    return record
