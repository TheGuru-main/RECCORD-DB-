"""RECCORD DB organisation roles API (Admin only)."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.authentication import AuthenticatedPrincipal, get_current_principal
from app.core.authorization import require_org_admin, require_org_member
from app.services.role_service import create_role, ensure_standard_roles, list_roles, set_role_active
from app.services.department_service import create_department, list_departments


router = APIRouter(prefix="/roles", tags=["roles"])


class CreateRoleRequest(BaseModel):
    organisation_id: str
    name: str = Field(min_length=1)


def _value(value):
    if isinstance(value, (UUID, datetime, date, Decimal)):
        return str(value)
    return value


def safe_role(role) -> dict:
    fields = ("id", "organisation_id", "name", "active", "catalogue_key", "created_at", "updated_at")
    return {field: _value(getattr(role, field)) for field in fields}


@router.get("/{organisation_id}")
def get_roles(
    organisation_id: str,
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
):
    require_org_member(principal, organisation_id)
    """List active roles for an organisation."""
    if ensure_standard_roles(db, organisation_id=organisation_id):
        db.commit()
    roles = list_roles(db, organisation_id=organisation_id)
    return {
        "organisation_id": organisation_id,
        "roles": [safe_role(r) for r in roles],
    }


@router.post("")
def create_organisation_role(
    payload: CreateRoleRequest,
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
):
    require_org_admin(principal, payload.organisation_id)
    """Admin creates a new role for the organisation."""
    try:
        role = create_role(
            db,
            organisation_id=payload.organisation_id,
            name=payload.name,
        )
        db.commit()
        db.refresh(role)

        return {
            "role": safe_role(role),
        }
    except ValueError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc


class CreateDepartmentRequest(BaseModel):
    organisation_id: str
    name: str = Field(min_length=1)


@router.post("/departments", status_code=201)
def create_department_endpoint(
    payload: CreateDepartmentRequest,
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
):
    require_org_admin(principal, payload.organisation_id)
    try:
        dept = create_department(db, organisation_id=payload.organisation_id, name=payload.name)
        db.commit()
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"id": str(dept.id), "name": dept.name, "active": dept.active}


@router.get("/departments/{organisation_id}")
def list_departments_endpoint(
    organisation_id: str,
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
):
    require_org_member(principal, organisation_id)
    return {
        "departments": [
            {"id": str(d.id), "name": d.name, "active": d.active}
            for d in list_departments(db, organisation_id=organisation_id)
        ]
    }


class RoleActiveRequest(BaseModel):
    active: bool


@router.patch("/{organisation_id}/{role_id}")
def set_role_active_endpoint(
    organisation_id: str,
    role_id: str,
    payload: RoleActiveRequest,
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
):
    require_org_admin(principal, organisation_id)
    try:
        role = set_role_active(db, organisation_id=organisation_id, role_id=role_id, active=payload.active)
        db.commit()
        db.refresh(role)
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return {"role": safe_role(role)}
