"""Guardian consent: open a request, confirm or refuse it, restrict a minor's features, and summarise for an institution."""

from __future__ import annotations

import hashlib
import secrets
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.guardian_consent import GuardianConsent
from app.models.user import User

RELATIONS = ("Father", "Mother", "Sponsor", "Guardian")


def _hash(credential: str) -> str:
    return hashlib.sha256(credential.encode("utf-8")).hexdigest()


def open_consent(
    db: Session,
    *,
    user: User,
    guardian_name: str,
    guardian_phone: str,
    relation: str,
    organisation_id=None,
) -> str:
    """Create a pending consent and restrict the account. Returns the one-time guardian credential."""
    guardian_name = (guardian_name or "").strip()
    guardian_phone = (guardian_phone or "").strip()
    relation = (relation or "").strip()
    if not guardian_name or not guardian_phone:
        raise ValueError("guardian name and phone are required")
    if relation not in RELATIONS:
        raise ValueError("relation must be one of: " + ", ".join(RELATIONS))
    credential = "GRD-" + secrets.token_urlsafe(18)
    db.add(
        GuardianConsent(
            user_id=user.id,
            organisation_id=organisation_id,
            guardian_name=guardian_name,
            guardian_phone=guardian_phone,
            relation=relation,
            credential_hash=_hash(credential),
            status="pending",
        )
    )
    user.restricted = True
    return credential


def _find_pending(db: Session, credential: str) -> GuardianConsent:
    row = db.scalar(select(GuardianConsent).where(GuardianConsent.credential_hash == _hash(credential.strip())))
    if row is None:
        raise ValueError("this guardian code is not recognised")
    if row.status != "pending":
        raise ValueError(f"this code has already been {row.status}")
    return row


def confirm_consent(db: Session, credential: str) -> GuardianConsent:
    row = _find_pending(db, credential)
    row.status = "confirmed"
    row.decided_at = datetime.now(timezone.utc)
    user = db.get(User, row.user_id)
    if user is not None:
        user.restricted = False
    return row


def refuse_consent(db: Session, credential: str) -> GuardianConsent:
    """The guardian refuses: the account stays restricted, nothing is deleted."""
    row = _find_pending(db, credential)
    row.status = "refused"
    row.decided_at = datetime.now(timezone.utc)
    return row


def require_unrestricted(user: User) -> None:
    """Call this before any biometric or location feature."""
    if getattr(user, "restricted", False):
        raise PermissionError("This feature needs guardian consent first")


def guardian_summary(db: Session, organisation_id) -> list[dict]:
    rows = db.scalars(select(GuardianConsent).where(GuardianConsent.organisation_id == organisation_id)).all()
    by_phone: dict = {}
    for r in rows:
        g = by_phone.setdefault(r.guardian_phone, {
            "guardian_name": r.guardian_name,
            "guardian_phone": r.guardian_phone,
            "relation": r.relation,
            "students": 0,
            "confirmed": 0,
            "pending": 0,
            "refused": 0,
        })
        g["students"] += 1
        g[r.status] = g.get(r.status, 0) + 1
    return sorted(by_phone.values(), key=lambda g: -g["students"])
