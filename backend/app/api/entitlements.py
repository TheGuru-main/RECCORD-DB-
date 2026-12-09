"""Entitlements API: the signed-in account's plan and usage."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.authentication import AuthenticatedPrincipal, get_current_principal
from app.core.database import get_db
from app.core.entitlements import EntitlementError
from app.services.entitlement_service import account_key, status

router = APIRouter(prefix="/entitlements", tags=["entitlements"])


@router.get("/me")
def my_entitlements(
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: Session = Depends(get_db),
):
    try:
        key = account_key(principal)
    except EntitlementError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    payload = status(db, key)
    db.commit()
    return payload
