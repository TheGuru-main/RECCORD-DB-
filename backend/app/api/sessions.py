"""Refresh and logout. Refresh renews the session; logout ends it."""

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.services.session_service import refresh_session, revoke_session
from app.services.token_service import decode_access_token

router = APIRouter(prefix="/auth", tags=["sessions"])


class RefreshRequest(BaseModel):
    refresh_token: str


@router.post("/refresh")
def refresh(payload: RefreshRequest, db: Session = Depends(get_db)):
    try:
        token = refresh_session(db, payload.refresh_token)
    except ValueError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    return {"access_token": str(token), "refresh_token": token.refresh_token, "token_type": "bearer"}


@router.post("/logout")
def logout(request: Request, db: Session = Depends(get_db)):
    header = request.headers.get("authorization", "")
    if not header.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="Not signed in")
    try:
        claims = decode_access_token(header.split(" ", 1)[1])
    except Exception as exc:
        raise HTTPException(status_code=401, detail="Not signed in") from exc
    revoke_session(db, claims)
    return {"status": "signed out"}
