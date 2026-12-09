"""Election host register / login (password, cross-device)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.database import get_db
from pydantic import BaseModel, Field

from app.services.host_auth_service import login_host, register_host
from app.services.phone_registry_service import claim_phone
from app.services.token_service import create_access_token
from app.core.phone import canonical_phone

router = APIRouter(prefix="/hosts", tags=["hosts"])


class HostRegisterRequest(BaseModel):
    host_phone: str = Field(min_length=7)
    host_name: str = Field(min_length=1)
    password: str = Field(min_length=6)
    identity_number: str | None = None


class HostLoginRequest(BaseModel):
    host_phone: str = Field(min_length=7)
    password: str = Field(min_length=6)


@router.post("/register")
def host_register(payload: HostRegisterRequest, db: Session = Depends(get_db)):
    try:
        claim_phone(db, canonical_phone(payload.host_phone), "host")
        result = register_host(
            host_phone=payload.host_phone,
            host_name=payload.host_name,
            password=payload.password,
            identity_number=payload.identity_number,
        )
        db.commit()
        token = create_access_token(subject=canonical_phone(payload.host_phone), account_type="host")
        return {**result, "access_token": token, "token_type": "bearer"}
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/login")
def host_login(payload: HostLoginRequest):
    try:
        result = login_host(
            host_phone=payload.host_phone,
            password=payload.password,
        )
    except ValueError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    token = create_access_token(subject=result["host_phone"], account_type="host")
    return {**result, "access_token": token, "token_type": "bearer"}
