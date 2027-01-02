"""RECCORD DB organisation role service.

Standard roles for the organisation's sector are seeded once, then the admin owns the list:
add, rename or remove. A removed standard role is never seeded back.
"""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.business_kinds import ORG_KINDS
from app.core.worker_roles import EDUCATION_ROLES, HOSPITALITY_ROLES, RETAIL_ROLES
from app.models.organisation import Organisation
from app.models.role import Role

SECTOR_ROLES = {
    "education": EDUCATION_ROLES,
    "retail": RETAIL_ROLES,
    "hospitality": HOSPITALITY_ROLES,
}

LEGACY_ORG_TYPE_SECTOR = {
    "school": "education",
    "hotel": "hospitality",
    "eatery": "hospitality",
    "merchant": "retail",
    "filling_station": "retail",
}


def organisation_sector(org: Organisation) -> str:
    kind = org.business_kind or org.org_type or ""
    if kind in LEGACY_ORG_TYPE_SECTOR:
        return LEGACY_ORG_TYPE_SECTOR[kind]
    groups = {code: group for code, _label, group in ORG_KINDS}
    group = groups.get(kind, "other")
    return group if group in SECTOR_ROLES else "general"


def ensure_standard_roles(db: Session, *, organisation_id) -> int:
    """Seed the sector's standard roles that the organisation does not already have. Returns how many were added."""
    org = db.get(Organisation, organisation_id)
    if org is None:
        return 0
    catalogue = SECTOR_ROLES.get(organisation_sector(org))
    if not catalogue:
        return 0
    stored = list(db.scalars(select(Role).where(Role.organisation_id == organisation_id)).all())
    known_keys = {r.catalogue_key for r in stored if r.catalogue_key}
    known_names = {r.name.strip().lower() for r in stored}
    added = 0
    for key, label in catalogue:
        if key in known_keys or label.strip().lower() in known_names:
            continue
        db.add(Role(organisation_id=organisation_id, name=label, active=True, catalogue_key=key))
        added += 1
    if added:
        db.flush()
    return added


def list_roles(
    db: Session,
    *,
    organisation_id: str,
) -> list[Role]:
    return list(
        db.scalars(
            select(Role).where(
                Role.organisation_id == organisation_id,
                Role.active.is_(True),
            )
        )
    )


def create_role(
    db: Session,
    *,
    organisation_id: str,
    name: str,
) -> Role:
    name = name.strip()
    if not name:
        raise ValueError("role name must not be empty")

    existing = db.scalar(
        select(Role).where(
            Role.organisation_id == organisation_id,
            Role.name == name,
        )
    )
    if existing is not None:
        raise ValueError("role name already exists")

    role = Role(
        organisation_id=organisation_id,
        name=name,
        active=True,
    )
    db.add(role)
    db.flush()
    return role


def set_role_active(db: Session, *, organisation_id, role_id, active: bool) -> Role:
    """Hide (active=False) or restore a role. The row is kept, so workers already under it keep their history."""
    try:
        rid = uuid.UUID(str(role_id))
    except ValueError as exc:
        raise ValueError("role not found") from exc
    role = db.scalar(select(Role).where(Role.id == rid, Role.organisation_id == organisation_id))
    if role is None:
        raise ValueError("role not found")
    role.active = bool(active)
    db.flush()
    return role
