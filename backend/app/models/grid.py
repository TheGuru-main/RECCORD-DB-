"""Grid state in PostgreSQL. Writes lock the instance row, so concurrent writes serialise.

B2 keeps the replica blobs. The authoritative cell state and rules live here.
"""

import uuid
from datetime import datetime

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Index, Integer, String, Text, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class GridInstance(Base):
    __tablename__ = "grid_instances"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_key: Mapped[str] = mapped_column(String(512), nullable=False, unique=True, index=True)
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    tenant_id: Mapped[str] = mapped_column(String(128), nullable=False)
    rows: Mapped[int] = mapped_column(Integer, nullable=False)
    cols: Mapped[int] = mapped_column(Integer, nullable=False)
    placement_version: Mapped[int] = mapped_column(Integer, nullable=False)
    access_rule: Mapped[str] = mapped_column(String(16), nullable=False)
    access_locked: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    rule_changes: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


class GridKey(Base):
    """Latest placement for each name+phone key within one instance."""

    __tablename__ = "grid_keys"

    instance_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("grid_instances.id", ondelete="CASCADE"), primary_key=True
    )
    gsp_key: Mapped[str] = mapped_column(String(512), primary_key=True)
    placement_id: Mapped[str] = mapped_column(String(64), nullable=False)
    revision: Mapped[int] = mapped_column(Integer, nullable=False, default=1)


class GridEntry(Base):
    __tablename__ = "grid_entries"
    __table_args__ = (Index("ix_grid_entries_instance_cell", "instance_id", "cell_index"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    instance_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("grid_instances.id", ondelete="CASCADE"), nullable=False, index=True
    )
    cell_index: Mapped[int] = mapped_column(Integer, nullable=False)
    replica_k: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    placement_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    object_id: Mapped[str] = mapped_column(String(64), nullable=False)
    object_name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    revision: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    parent_placement_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    marker: Mapped[str | None] = mapped_column(String(64), nullable=True)
    access_rule: Mapped[str] = mapped_column(String(16), nullable=False, default="append_only")
    author_name: Mapped[str | None] = mapped_column(String(160), nullable=True)
    author_role: Mapped[str | None] = mapped_column(String(120), nullable=True)
    author_department: Mapped[str | None] = mapped_column(String(120), nullable=True)
    start_row: Mapped[int] = mapped_column(Integer, nullable=False)
    start_col: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
