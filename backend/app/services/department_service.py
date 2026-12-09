"""Department rules: create, list, and check against the organisation."""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.org_rules import normalise_department
from app.models.department import Department


def _uid(value: object) -> uuid.UUID:
    return value if isinstance(value, uuid.UUID) else uuid.UUID(str(value))


def create_department(db: Session, *, organisation_id: object, name: str) -> Department:
    cleaned = normalise_department(name)
    org_id = _uid(organisation_id)
    exists = db.scalar(
        select(Department.id).where(Department.organisation_id == org_id, Department.name == cleaned).limit(1)
    )
    if exists is not None:
        raise ValueError("department already exists")
    dept = Department(organisation_id=org_id, name=cleaned, active=True)
    db.add(dept)
    db.flush()
    return dept


def list_departments(db: Session, *, organisation_id: object) -> list[Department]:
    return list(
        db.scalars(
            select(Department).where(Department.organisation_id == _uid(organisation_id)).order_by(Department.name)
        ).all()
    )


def department_names(db: Session, organisation_id: object) -> list[str]:
    return list(
        db.scalars(
            select(Department.name)
            .where(Department.organisation_id == _uid(organisation_id), Department.active.is_(True))
            .order_by(Department.name)
        ).all()
    )


def require_department(db: Session, organisation_id: object, name: str) -> None:
    cleaned = normalise_department(name)
    found = db.scalar(
        select(Department.id)
        .where(
            Department.organisation_id == _uid(organisation_id),
            Department.name == cleaned,
            Department.active.is_(True),
        )
        .limit(1)
    )
    if found is None:
        raise ValueError("selected department is not active for this organisation")
