"""RECCORD DB worker registration and authentication service."""

from __future__ import annotations

import secrets
import uuid
from dataclasses import dataclass

from app.services.phone_registry_service import claim_phone
from app.core.org_rules import normalise_department
from app.services.department_service import department_names, require_department
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.identity import require_phone_uid
from app.models.organisation import Organisation
from app.models.role import Role
from app.models.user import User
from app.models.worker import Worker
from app.services.auth_service import hash_password, verify_password
from app.services.session_service import mint_session_token


@dataclass(frozen=True)
class WorkerRegistrationResult:
    """Pending worker — no Startrow (messaging Startrow later)."""

    user: User
    worker: Worker
    organisation: Organisation


@dataclass(frozen=True)
class WorkerLoginResult:
    user: User
    worker: Worker
    organisation: Organisation
    access_token: str


@dataclass(frozen=True)
class WorkerRoleLookupResult:
    organisation: Organisation
    roles: list[Role]


def build_worker_credential_identity(
    *,
    organisation: Organisation,
    worker_id: str,
) -> str:
    """
    Preferred: display_name : org_phone : WRK-...
    Legacy (still accepted): display_name : org_uuid : WRK-...
    """
    organisation_name = (organisation.display_name or organisation.business_name or "").strip()
    canonical_worker_id = (worker_id or "").strip()
    if not organisation_name:
        raise ValueError("organisation name must not be empty")
    if not canonical_worker_id:
        raise ValueError("worker_id must not be empty")

    phone = (organisation.phone or "").strip()
    if phone:
        try:
            phone = require_phone_uid(phone, field="organisation.phone")
            return f"{organisation_name}:{phone}:{canonical_worker_id}"
        except ValueError:
            pass
    return f"{organisation_name}:{organisation.id}:{canonical_worker_id}"


def generate_worker_id() -> str:
    return f"WRK-{secrets.token_urlsafe(12)}"


def get_organisation_from_worker_credential(
    db: Session,
    *,
    worker_credential: str,
) -> Organisation:
    credential = (worker_credential or "").strip()
    if not credential:
        raise ValueError("invalid Worker Credential")

    try:
        display_name, middle, worker_id = credential.rsplit(":", 2)
    except ValueError:
        raise ValueError("invalid Worker Credential") from None

    if not display_name or not worker_id:
        raise ValueError("invalid Worker Credential")

    organisation = None

    # Phone-middle form
    try:
        phone = require_phone_uid(middle, field="credential_phone")
        organisation = db.scalar(
            select(Organisation).where(
                Organisation.phone == phone,
                Organisation.worker_id == worker_id,
            )
        )
    except ValueError:
        organisation = None

    # Legacy UUID-middle form
    if organisation is None:
        try:
            org_uuid = uuid.UUID(middle)
            organisation = db.scalar(
                select(Organisation).where(
                    Organisation.id == org_uuid,
                    Organisation.worker_id == worker_id,
                )
            )
        except ValueError:
            organisation = None

    if organisation is None:
        raise ValueError("invalid Worker Credential")

    if not verify_password(credential, organisation.worker_registration_credential_hash):
        # Allow re-hash miss if admin copied phone-form after UUID issue: try rebuild match
        raise ValueError("invalid Worker Credential")

    return organisation


def get_worker_registration_roles(
    db: Session,
    *,
    worker_credential: str,
) -> WorkerRoleLookupResult:
    organisation = get_organisation_from_worker_credential(
        db, worker_credential=worker_credential
    )
    roles = list(
        db.scalars(
            select(Role)
            .where(
                Role.organisation_id == organisation.id,
                Role.active.is_(True),
            )
            .order_by(Role.name.asc(), Role.id.asc())
        ).all()
    )
    return WorkerRoleLookupResult(organisation=organisation, roles=roles)


def register_worker(
    db: Session,
    *,
    worker_credential: str,
    worker_phone: str,
    worker_password: str,
    name: str,
    role: str,
    department: str | None = None,
    custom_label: str | None = None,
) -> WorkerRegistrationResult:
    """Create pending worker. No GSP Startrow."""
    worker_phone = require_phone_uid(worker_phone.strip(), field="worker_phone")
    name = name.strip()
    requested_role = role.strip()
    label = " ".join((custom_label or "").split()) or None
    if label and len(label) > 80:
        raise ValueError("custom role label must be at most 80 characters")

    if not worker_password:
        raise ValueError("worker password must not be empty")
    if not name:
        raise ValueError("worker name must not be empty")
    if not requested_role:
        raise ValueError("worker role must not be empty")

    organisation = get_organisation_from_worker_credential(
        db, worker_credential=worker_credential
    )

    organisation_role = db.scalar(
        select(Role)
        .where(
            Role.organisation_id == organisation.id,
            Role.name == requested_role,
            Role.active.is_(True),
        )
        .limit(1)
    )
    if organisation_role is None:
        raise ValueError("selected role is not active for this organisation")
    if department_names(db, organisation.id):
        if not department:
            raise ValueError("department is required for this organisation")
        department = normalise_department(department)
        require_department(db, organisation.id, department)
    else:
        department = None

    if db.scalar(select(User.id).where(User.phone == worker_phone).limit(1)):
        raise ValueError("phone number is already registered")
    if db.scalar(select(User.id).where(User.username == worker_phone).limit(1)):
        raise ValueError("phone number is already registered")
    claim_phone(db, worker_phone, "worker")

    user = User(
        username=worker_phone,
        password_hash=hash_password(worker_password),
        name=name,
        phone=worker_phone,
        account_type="worker",
        organisation_id=organisation.id,
        status="pending",
        department=department,
    )
    db.add(user)
    db.flush()

    worker = Worker(
        user_id=user.id,
        organisation_id=organisation.id,
        role=organisation_role.name,
        custom_label=label,
        status="pending",
    )
    db.add(worker)
    db.flush()

    return WorkerRegistrationResult(
        user=user,
        worker=worker,
        organisation=organisation,
    )


def login_worker(
    db: Session,
    *,
    worker_phone: str,
    worker_password: str,
) -> WorkerLoginResult | None:
    """Only after admin approve (user+worker active). Rejected cannot login."""
    worker_phone = require_phone_uid(worker_phone.strip(), field="worker_phone")

    user = db.scalar(
        select(User).where(
            User.phone == worker_phone,
            User.account_type == "worker",
            User.status == "active",
        )
    )
    if user is None or user.organisation_id is None:
        return None
    if not verify_password(worker_password, user.password_hash):
        return None

    worker = db.scalar(
        select(Worker).where(
            Worker.user_id == user.id,
            Worker.organisation_id == user.organisation_id,
            Worker.status == "active",
        )
    )
    if worker is None:
        return None

    organisation = db.get(Organisation, user.organisation_id)
    if organisation is None:
        return None

    access_token = mint_session_token(db, 
        subject=str(user.id),
        account_type="worker",
        organisation_id=str(organisation.id),
    )
    return WorkerLoginResult(
        user=user,
        worker=worker,
        organisation=organisation,
        access_token=access_token,
    )
