"""Read and set a worker's tool switches. Only the organisation admin may set them."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.worker_tools import DEFAULT_ON, TOOLS, validate_tool
from app.models.worker_tools import WorkerToolGrant


def grants_for(db: Session, worker_id) -> dict:
    rows = db.scalars(select(WorkerToolGrant).where(WorkerToolGrant.worker_id == worker_id)).all()
    stored = {r.tool: r.enabled for r in rows}
    return {key: stored.get(key, key in DEFAULT_ON) for key, _, _ in TOOLS}


def catalogue() -> list:
    return [{"key": key, "label": label} for key, label, _ in TOOLS]


def set_grant(db: Session, *, worker_id, tool: str, enabled: bool, by_user_id) -> dict:
    validate_tool(tool)
    row = db.scalar(select(WorkerToolGrant).where(
        WorkerToolGrant.worker_id == worker_id, WorkerToolGrant.tool == tool))
    if row is None:
        row = WorkerToolGrant(worker_id=worker_id, tool=tool)
        db.add(row)
    row.enabled = bool(enabled)
    row.set_by_user_id = by_user_id
    row.updated_at = datetime.now(timezone.utc)
    db.commit()
    return grants_for(db, worker_id)


def worker_has_tool(db: Session, user_id, tool: str) -> bool:
    """True when the worker linked to this user has the tool switched on."""
    from app.models.worker import Worker
    worker = db.scalar(select(Worker).where(Worker.user_id == user_id))
    if worker is None:
        return False
    return bool(grants_for(db, worker.id).get(tool))

