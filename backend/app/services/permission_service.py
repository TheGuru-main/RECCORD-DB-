"""Central worker tool enforcement. Non-workers are left unchanged."""

from __future__ import annotations

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.core.authentication import AuthenticatedPrincipal
from app.core.worker_tools import validate_tool
from app.services.worker_tools_service import grants_for

# Always available to every active worker (not admin-toggled off).
ALWAYS_ON_TOOLS = frozenset({"wordbud"})


def require_worker_tool(db: Session, principal: AuthenticatedPrincipal, tool: str) -> None:
    """
    Gate a worker-only capability.
    Regular users and organisation admins pass through without grant checks.
    """
    if principal.account_type != "worker":
        return

    validate_tool(tool)

    if principal.worker is None or getattr(principal.worker, "status", None) != "active":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Worker membership is not active",
        )
    if principal.organisation is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Worker has no organisation context",
        )

    if tool in ALWAYS_ON_TOOLS:
        return

    enabled = grants_for(db, principal.worker.id)
    if not enabled.get(tool, False):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Tool '{tool}' is disabled for this worker",
        )
