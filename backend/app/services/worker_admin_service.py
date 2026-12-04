"""RECCORD DB worker administration service (Admin only)."""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.organisation import Organisation
from app.models.user import User
from app.models.worker import Worker


@dataclass(frozen=True)
class WorkerApprovalResult:
    worker: Worker
    user: User | None
    organisation: Organisation | None


def list_pending_workers(db: Session, *, organisation_id: str) -> list[Worker]:
    return list(
        db.scalars(
            select(Worker).where(
                Worker.organisation_id == organisation_id,
                Worker.status == "pending",
            )
        )
    )


def list_organisation_workers(db: Session, *, organisation_id: str) -> list[Worker]:
    return list(
        db.scalars(select(Worker).where(Worker.organisation_id == organisation_id))
    )


def approve_worker(
    db: Session,
    *,
    organisation_id: str,
    worker_id: str,
) -> WorkerApprovalResult:
    """Approve → worker+user status active → login allowed."""
    worker = db.scalar(
        select(Worker).where(
            Worker.id == worker_id,
            Worker.organisation_id == organisation_id,
        )
    )
    if worker is None:
        raise ValueError("worker not found")
    if worker.status != "pending":
        raise ValueError("worker is not in pending state")

    worker.status = "active"
    user = db.get(User, worker.user_id)
    if user is not None:
        user.status = "active"
    db.flush()

    organisation = db.get(Organisation, worker.organisation_id)
    return WorkerApprovalResult(worker=worker, user=user, organisation=organisation)


def reject_worker(
    db: Session,
    *,
    organisation_id: str,
    worker_id: str,
) -> WorkerApprovalResult:
    """Reject → worker+user rejected → login blocked."""
    worker = db.scalar(
        select(Worker).where(
            Worker.id == worker_id,
            Worker.organisation_id == organisation_id,
        )
    )
    if worker is None:
        raise ValueError("worker not found")
    if worker.status != "pending":
        raise ValueError("worker is not in pending state")

    worker.status = "rejected"
    user = db.get(User, worker.user_id)
    if user is not None:
        user.status = "rejected"
    db.flush()

    organisation = db.get(Organisation, worker.organisation_id)
    return WorkerApprovalResult(worker=worker, user=user, organisation=organisation)
