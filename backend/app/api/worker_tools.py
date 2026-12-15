"""Worker tool switches. Admins set them for workers in their organisation; workers read their own."""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.authentication import AuthenticatedPrincipal, get_current_principal
from app.core.database import get_db
from app.models.worker import Worker
from app.services.worker_tools_service import catalogue, grants_for, set_grant

router = APIRouter(prefix="/workers", tags=["worker tools"])


class ToolSwitch(BaseModel):
    enabled: bool


def _own_worker(db: Session, principal: AuthenticatedPrincipal) -> Worker:
    if principal.account_type != "worker" or principal.user is None:
        raise HTTPException(status_code=403, detail="Workers only")
    worker = db.scalar(select(Worker).where(Worker.user_id == principal.user.id))
    if worker is None:
        raise HTTPException(status_code=404, detail="Worker record not found")
    return worker


def _admin_worker(db: Session, principal: AuthenticatedPrincipal, worker_id: str) -> Worker:
    if principal.account_type != "organisation" or principal.organisation is None:
        raise HTTPException(status_code=403, detail="Organisation admins only")
    try:
        import uuid as _uuid
        wid = _uuid.UUID(worker_id)
    except ValueError:
        raise HTTPException(status_code=404, detail="Worker not found") from None
    worker = db.get(Worker, wid)
    if worker is None or worker.organisation_id != principal.organisation.id:
        raise HTTPException(status_code=404, detail="Worker not found")
    return worker


@router.get("/me/tools")
def my_tools(principal: AuthenticatedPrincipal = Depends(get_current_principal), db: Session = Depends(get_db)):
    worker = _own_worker(db, principal)
    return {"tools": catalogue(), "enabled": grants_for(db, worker.id)}


@router.get("/{worker_id}/tools")
def worker_tools(worker_id: str, principal: AuthenticatedPrincipal = Depends(get_current_principal),
                 db: Session = Depends(get_db)):
    worker = _admin_worker(db, principal, worker_id)
    return {"tools": catalogue(), "enabled": grants_for(db, worker.id)}


@router.put("/{worker_id}/tools/{tool}")
def set_worker_tool(worker_id: str, tool: str, payload: ToolSwitch,
                    principal: AuthenticatedPrincipal = Depends(get_current_principal),
                    db: Session = Depends(get_db)):
    worker = _admin_worker(db, principal, worker_id)
    try:
        enabled = set_grant(db, worker_id=worker.id, tool=tool, enabled=payload.enabled,
                            by_user_id=principal.user.id if principal.user else None)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"tools": catalogue(), "enabled": enabled}
