"""Host inbox: messages placed on the host's election grids (for example, age refusals)."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.phone import canonical_phone
from app.models.grid import GridEntry, GridInstance

MESSAGE_PREFIX = "message:"


def is_host_message(description: str | None) -> bool:
    return (description or "").startswith(MESSAGE_PREFIX)


def host_election_prefix_for(host_phone: str) -> str:
    return f"tenants/election-host/{canonical_phone(host_phone)}/elections/"


def list_host_messages(db: Session, *, host_phone: str, limit: int = 200) -> list[dict]:
    rows = db.execute(
        select(GridEntry, GridInstance.tenant_id)
        .join(GridInstance, GridEntry.instance_id == GridInstance.id)
        .where(
            GridInstance.tenant_key.startswith(host_election_prefix_for(host_phone)),
            GridEntry.description.startswith(MESSAGE_PREFIX),
            GridEntry.replica_k == 0,
        )
        .order_by(GridEntry.created_at.desc())
        .limit(limit)
    ).all()
    return [
        {
            "election_id": tenant_id,
            "voter_name": entry.object_name,
            "message": entry.description,
            "created_at": entry.created_at.isoformat() if entry.created_at else None,
        }
        for entry, tenant_id in rows
    ]
