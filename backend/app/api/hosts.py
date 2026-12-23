"""Election host register / login (password, cross-device)."""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.phone import canonical_phone
from app.services.host_auth_service import login_host, register_host
from app.services.phone_registry_service import claim_phone
from app.services.session_service import mint_session_token

router = APIRouter(prefix="/hosts", tags=["hosts"])


class HostRegisterRequest(BaseModel):
    host_phone: str = Field(min_length=7)
    host_name: str = Field(min_length=1)
    password: str = Field(min_length=6)
    identity_number: str | None = None
    date_of_birth: date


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
            date_of_birth=payload.date_of_birth,
        )
        db.commit()
        token = mint_session_token(db, subject=canonical_phone(payload.host_phone), account_type="host")
        return {**result, "access_token": token, "refresh_token": getattr(token, "refresh_token", ""), "token_type": "bearer"}
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/login")
def host_login(payload: HostLoginRequest, db: Session = Depends(get_db)):
    try:
        result = login_host(
            host_phone=payload.host_phone,
            password=payload.password,
        )
    except ValueError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    token = mint_session_token(db, subject=result["host_phone"], account_type="host")
    return {**result, "access_token": token, "refresh_token": getattr(token, "refresh_token", ""), "token_type": "bearer"}
