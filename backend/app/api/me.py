"""Identity for the signed-in account. The screens read this instead of local storage."""

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.authentication import AuthenticatedPrincipal, get_current_principal
from app.core.database import get_db
from app.models.worker import Worker
from app.services.worker_tools_service import grants_for

router = APIRouter(tags=["me"])


@router.get("/me")
def me(principal: AuthenticatedPrincipal = Depends(get_current_principal), db: Session = Depends(get_db)):
    account = principal.account_type
    org = getattr(principal, "organisation", None)
    worker = None
    tools: dict = {}
    if account == "worker" and principal.user is not None:
        w = db.scalar(select(Worker).where(Worker.user_id == principal.user.id))
        if w is not None:
            worker = {"id": str(w.id), "role": w.role, "status": w.status}
            tools = grants_for(db, w.id)
    return {
        "account_type": account,
        "organisation_id": str(org.id) if org is not None else None,
        "is_org_admin": account == "organisation",
        "worker": worker,
        "tools": tools,
        "is_department_admin": bool(tools.get("department_admin")),
    }
