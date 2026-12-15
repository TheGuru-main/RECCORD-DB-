"""Single-device sessions. Minting replaces the account's session, so older devices stop."""

from __future__ import annotations

import hashlib
import secrets
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.session import AccountSession
from app.services.token_service import create_access_token

SESSION_DAYS = 365


class TokenStr(str):
    """An access token that also carries its refresh token."""

    refresh_token: str = ""


def _hash(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _account_key(account_type: str, subject: str) -> str:
    return f"{account_type}:{subject}"


def _issue(db: Session, row: AccountSession, *, subject, account_type, organisation_id) -> TokenStr:
    sid = str(uuid.uuid4())
    refresh = secrets.token_urlsafe(32)
    now = datetime.now(timezone.utc)
    row.session_id = sid
    row.refresh_hash = _hash(refresh)
    row.subject = subject
    row.account_type = account_type
    row.organisation_id = organisation_id
    row.expires_at = now + timedelta(days=SESSION_DAYS)
    access = create_access_token(subject=subject, account_type=account_type,
                                 organisation_id=organisation_id, session_id=sid)
    token = TokenStr(access)
    token.refresh_token = refresh
    return token


def mint_session_token(db: Session, *, subject: str, account_type: str,
                       organisation_id: str | None = None) -> TokenStr:
    """Start this account's one session. Any other device's session stops working."""
    key = _account_key(account_type, subject)
    row = db.get(AccountSession, key)
    if row is None:
        row = AccountSession(account_key=key, session_id="", refresh_hash="", subject=subject,
                             account_type=account_type, organisation_id=organisation_id,
                             expires_at=datetime.now(timezone.utc))
        db.add(row)
    token = _issue(db, row, subject=subject, account_type=account_type, organisation_id=organisation_id)
    db.commit()
    return token


def check_session(db: Session, claims: dict) -> None:
    """Raise ValueError unless the token's session is this account's current, unexpired session."""
    sid = claims.get("sid")
    if not sid:
        raise ValueError("Session expired. Please sign in again.")
    row = db.get(AccountSession, _account_key(claims.get("account_type", ""), claims.get("sub", "")))
    if row is None or row.session_id != sid:
        raise ValueError("Signed in on another device. Please sign in again.")
    if row.expires_at <= datetime.now(timezone.utc):
        raise ValueError("Session expired. Please sign in again.")


def refresh_session(db: Session, refresh_token: str) -> TokenStr:
    row = db.scalar(select(AccountSession).where(AccountSession.refresh_hash == _hash(refresh_token)))
    if row is None or row.expires_at <= datetime.now(timezone.utc):
        raise ValueError("Session expired. Please sign in again.")
    token = _issue(db, row, subject=row.subject, account_type=row.account_type,
                   organisation_id=row.organisation_id)
    db.commit()
    return token


def revoke_session(db: Session, claims: dict) -> None:
    row = db.get(AccountSession, _account_key(claims.get("account_type", ""), claims.get("sub", "")))
    if row is not None and row.session_id == claims.get("sid"):
        db.delete(row)
        db.commit()
