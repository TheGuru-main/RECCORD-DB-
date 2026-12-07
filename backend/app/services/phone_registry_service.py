"""Claim phone numbers across every account type. A phone can hold one account only."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.organisation import Organisation
from app.models.phone_registry import PhoneRegistry
from app.models.user import User


def phone_taken(db: Session, phone: str) -> bool:
    if db.get(PhoneRegistry, phone) is not None:
        return True
    if db.scalar(select(User.id).where(User.phone == phone).limit(1)):
        return True
    return db.scalar(select(Organisation.id).where(Organisation.phone == phone).limit(1)) is not None


def claim_phone(db: Session, phone: str, account_type: str) -> None:
    """Reserve the phone for one account. Raises if the phone is already in use anywhere."""
    if phone_taken(db, phone):
        raise ValueError("phone number is already registered on RECCORD DB")
    db.add(PhoneRegistry(phone=phone, account_type=account_type))
