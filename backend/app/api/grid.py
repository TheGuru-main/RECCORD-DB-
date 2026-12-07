"""Per-tenant grid read API."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel

from app.core.authentication import AuthenticatedPrincipal, get_current_principal
from app.services.grid_service import GridRuleError, get_tenant_grid_meta, set_access_rule

router = APIRouter(prefix="/grid", tags=["grid"])


@router.get("")
def get_my_grid(
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
):
    if principal.account_type == "regular" and principal.user is not None:
        return get_tenant_grid_meta(
            kind="regular",
            tenant_id=str(principal.user.id),
        )

    if principal.account_type == "organisation" and principal.organisation is not None:
        return get_tenant_grid_meta(
            kind="organisation",
            tenant_id=str(principal.organisation.id),
        )

    if principal.account_type == "worker" and principal.organisation is not None:
        return get_tenant_grid_meta(
            kind="organisation",
            tenant_id=str(principal.organisation.id),
        )

    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="No tenant grid for this account",
    )


class AccessRuleChange(BaseModel):
    access_rule: str


@router.patch("/access-rule")
def change_access_rule(
    payload: AccessRuleChange,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
):
    """Admin exception to locking. An org admin changes the org grid; a regular user changes their own."""
    if principal.account_type == "organisation" and principal.organisation is not None:
        kind, tenant_id = "organisation", str(principal.organisation.id)
    elif principal.account_type == "regular" and principal.user is not None:
        kind, tenant_id = "regular", str(principal.user.id)
    else:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only an admin can change the access rule",
        )
    try:
        return set_access_rule(kind=kind, tenant_id=tenant_id, access_rule=payload.access_rule)
    except GridRuleError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
