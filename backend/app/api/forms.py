"""Polls and surveys API. Owners create and share; anyone with a valid link responds."""

from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.authentication import AuthenticatedPrincipal, get_current_principal
from app.core.database import get_db
from app.core.entitlements import EntitlementError
from app.core.forms_rules import FormRuleError
from app.models.forms import Form
from app.services import forms_service
from app.services.entitlement_service import account_key

router = APIRouter(prefix="/forms", tags=["forms"])


class QuestionIn(BaseModel):
    prompt: str
    qtype: str = "text"
    options: list[str] = Field(default_factory=list)
    required: bool = False


class FormCreate(BaseModel):
    kind: str
    title: str
    description: str = ""
    questions: list[QuestionIn]
    closes_at: datetime | None = None


class LinkCreate(BaseModel):
    label: str = "Link"
    expires_at: datetime | None = None
    max_responses: int | None = Field(default=None, ge=1, le=100000)


class ResponseIn(BaseModel):
    username: str
    answers: dict[str, Any] = Field(default_factory=dict)


def _owner(principal: AuthenticatedPrincipal) -> str:
    try:
        return account_key(principal)
    except EntitlementError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc


def _fail(exc: Exception) -> HTTPException:
    if isinstance(exc, EntitlementError):
        return HTTPException(status_code=429, detail=str(exc))
    return HTTPException(status_code=400, detail=str(exc))


@router.post("", status_code=201)
def create_form_endpoint(payload: FormCreate, principal: AuthenticatedPrincipal = Depends(get_current_principal),
                         db: Session = Depends(get_db)):
    key = _owner(principal)
    try:
        form = forms_service.create_form(db, owner_key=key, kind=payload.kind, title=payload.title,
                                         description=payload.description,
                                         questions=[q.model_dump() for q in payload.questions],
                                         closes_at=payload.closes_at)
        db.commit()
    except (FormRuleError, EntitlementError) as exc:
        db.rollback()
        raise _fail(exc) from exc
    return {"id": str(form.id), "kind": form.kind, "title": form.title}


@router.get("")
def list_forms_endpoint(principal: AuthenticatedPrincipal = Depends(get_current_principal),
                        db: Session = Depends(get_db)):
    key = _owner(principal)
    forms = db.scalars(select(Form).where(Form.owner_key == key).order_by(Form.created_at.desc())).all()
    return {"forms": [{"id": str(f.id), "kind": f.kind, "title": f.title, "status": f.status,
                       "created_at": f.created_at.isoformat()} for f in forms]}


@router.post("/{form_id}/links", status_code=201)
def create_link_endpoint(form_id: str, payload: LinkCreate,
                         principal: AuthenticatedPrincipal = Depends(get_current_principal),
                         db: Session = Depends(get_db)):
    key = _owner(principal)
    try:
        form = forms_service.owned_form(db, form_id, key)
        raw = forms_service.create_link(db, form=form, label=payload.label, expires_at=payload.expires_at,
                                        max_responses=payload.max_responses)
        db.commit()
    except (FormRuleError, ValueError) as exc:
        db.rollback()
        raise _fail(exc) from exc
    return {"token": raw, "path": f"/pages/form.html?t={raw}"}


@router.get("/{form_id}/results")
def results_endpoint(form_id: str, principal: AuthenticatedPrincipal = Depends(get_current_principal),
                     db: Session = Depends(get_db)):
    key = _owner(principal)
    try:
        form = forms_service.owned_form(db, form_id, key)
    except FormRuleError as exc:
        raise _fail(exc) from exc
    return forms_service.results(db, form)


@router.get("/public/{token}")
def public_form_endpoint(token: str, db: Session = Depends(get_db)):
    try:
        return forms_service.public_form(db, token)
    except FormRuleError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/public/{token}/respond", status_code=201)
def respond_endpoint(token: str, payload: ResponseIn, db: Session = Depends(get_db)):
    try:
        form = forms_service.respond(db, token=token, username=payload.username, answers=payload.answers)
        from app.services.notification_service import notify
        notify(db, recipients=[form.owner_key], kind="form_response",
               params={"who": payload.username, "title": form.title})
        db.commit()
    except FormRuleError as exc:
        db.rollback()
        raise _fail(exc) from exc
    return {"status": "recorded"}
