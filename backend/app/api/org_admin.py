"""Organisation admin: overview, organisation details and editing, credential rotation.

Every route checks that the caller is an admin of the organisation named in the path.
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.authentication import AuthenticatedPrincipal, get_current_principal
from app.core.authorization import require_org_admin
from app.core.database import get_db
from app.models.department import Department
from app.models.object import ObjectRecord
from app.models.organisation import Organisation
from app.models.role import Role
from app.models.worker import Worker
from app.services.auth_service import hash_password
from app.services.worker_credential_service import (
    build_worker_credential_identity,
    generate_worker_id,
    require_phone_uid,
)

router = APIRouter(prefix="/org-admin", tags=["org admin"])
ORG_TYPES = {"school", "records", "association", "merchant", "eatery", "filling_station", "hotel", "other"}


class DetailsUpdate(BaseModel):
    business_name: str | None = Field(default=None, max_length=255)
    display_name: str | None = Field(default=None, max_length=255)
    phone: str | None = Field(default=None, max_length=32)
    state: str | None = Field(default=None, max_length=64)
    lga: str | None = Field(default=None, max_length=64)
    address: str | None = Field(default=None, max_length=1000)
    email: str | None = Field(default=None, max_length=255)
    org_type: str | None = None


def _org(db: Session, principal: AuthenticatedPrincipal, org_id: str) -> Organisation:
    try:
        oid = uuid.UUID(org_id)
    except ValueError:
        raise HTTPException(status_code=404, detail="Organisation not found") from None
    require_org_admin(principal, oid)
    org = db.get(Organisation, oid)
    if org is None:
        raise HTTPException(status_code=404, detail="Organisation not found")
    return org


def _rotate(db: Session, org: Organisation) -> str:
    org.worker_id = generate_worker_id()
    credential = build_worker_credential_identity(organisation=org, worker_id=org.worker_id)
    org.worker_registration_credential_hash = hash_password(credential)
    return credential


@router.get("/{org_id}/overview")
def overview(org_id: str, principal: AuthenticatedPrincipal = Depends(get_current_principal),
             db: Session = Depends(get_db)):
    org = _org(db, principal, org_id)
    rows = db.execute(select(Worker.status, func.count()).where(Worker.organisation_id == org.id)
                      .group_by(Worker.status)).all()
    workers = {status: count for status, count in rows}
    return {
        "workers": {
            "approved": workers.get("approved", 0),
            "pending": workers.get("pending", 0),
            "removed": workers.get("removed", 0),
        },
        "roles": db.scalar(select(func.count()).select_from(Role).where(Role.organisation_id == org.id)) or 0,
        "departments": db.scalar(select(func.count()).select_from(Department)
                                 .where(Department.organisation_id == org.id)) or 0,
        "commits": db.scalar(select(func.count()).select_from(ObjectRecord)
                             .where(ObjectRecord.organisation_id == org.id)) or 0,
    }


@router.get("/{org_id}/details")
def details(org_id: str, principal: AuthenticatedPrincipal = Depends(get_current_principal),
            db: Session = Depends(get_db)):
    org = _org(db, principal, org_id)
    return {
        "business_name": org.business_name or "",
        "display_name": org.display_name or "",
        "phone": org.phone or "",
        "state": org.state or "",
        "lga": org.lga or "",
        "address": org.address or "",
        "email": org.email or "",
        "org_type": org.org_type or "",
        "country": org.country or "",
    }


@router.patch("/{org_id}/details")
def update_details(org_id: str, payload: DetailsUpdate,
                   principal: AuthenticatedPrincipal = Depends(get_current_principal),
                   db: Session = Depends(get_db)):
    org = _org(db, principal, org_id)
    fields = payload.model_dump(exclude_unset=True)
    if "business_name" in fields and not (fields["business_name"] or "").strip():
        raise HTTPException(status_code=400, detail="Business name cannot be empty")
    if "display_name" in fields and not (fields["display_name"] or "").strip():
        raise HTTPException(status_code=400, detail="Display name cannot be empty")
    if "email" in fields and fields["email"] and "@" not in fields["email"]:
        raise HTTPException(status_code=400, detail="Email must contain @")
    if "org_type" in fields and fields["org_type"] and fields["org_type"] not in ORG_TYPES:
        raise HTTPException(status_code=400, detail="Unknown organisation type")
    if "phone" in fields and fields["phone"]:
        try:
            fields["phone"] = require_phone_uid(fields["phone"], field="phone")
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    identity_changed = (
        ("display_name" in fields and fields["display_name"] != org.display_name)
        or ("phone" in fields and fields["phone"] != org.phone)
    )
    for key, value in fields.items():
        if isinstance(value, str):
            value = value.strip()
        setattr(org, key, value or None if key not in ("business_name", "display_name") else value)

    credential = _rotate(db, org) if identity_changed else None
    db.commit()
    return {"status": "saved", "credential": credential}


@router.post("/{org_id}/credential/rotate")
def rotate_credential(org_id: str, principal: AuthenticatedPrincipal = Depends(get_current_principal),
                      db: Session = Depends(get_db)):
    org = _org(db, principal, org_id)
    credential = _rotate(db, org)
    db.commit()
    return {"status": "rotated", "credential": credential}
