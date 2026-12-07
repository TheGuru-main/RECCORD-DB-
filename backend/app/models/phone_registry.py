"""Cross-account phone registry: one phone, one account, across the whole app."""

from sqlalchemy import Column, DateTime, String, func

from app.core.database import Base


class PhoneRegistry(Base):
    __tablename__ = "phone_registry"

    phone = Column(String(32), primary_key=True)
    account_type = Column(String(32), nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
