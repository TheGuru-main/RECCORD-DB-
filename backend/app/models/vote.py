"""RECCORD DB E-Voting ballot (anonymous).

A ballot holds the candidate, the polling unit, and a receipt hash. It holds no
voter identity, no grid position, and no timestamp, so it cannot be linked to
the roll or the host grid. Voter roll status lives on ElectionVoter and in the
host grid as roll status only.
"""

import uuid

from sqlalchemy import ForeignKey, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class Vote(Base):
    __tablename__ = "votes"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )

    election_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("elections.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    candidate_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("candidates.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    polling_unit: Mapped[str | None] = mapped_column(String(64), nullable=True)

    receipt_hash: Mapped[str] = mapped_column(String(128), nullable=False, unique=True)
