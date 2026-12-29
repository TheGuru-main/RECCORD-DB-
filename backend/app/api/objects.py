"""Authenticated object API routes."""

from __future__ import annotations

from fastapi import HTTPException
from app.core.grid_to_scope import validate_target

import logging
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.authentication import AuthenticatedPrincipal, get_current_principal
from app.core.database import get_db
from app.core.identity import require_phone_uid
from app.schemas.object import ObjectCreate, ObjectRead
from app.services.grid_service import GridRuleError, write_object_placement
from app.models.object import ObjectRecord
from app.services.object_service import create_object, get_object
from app.services.word_index_service import index_commit

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/objects", tags=["objects"])


class ObjectCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    description: str | None = None
    language: str | None = "en"
    revision_of: str | None = None


def _require_account_context(
    principal: AuthenticatedPrincipal,
) -> tuple[uuid.UUID | None, uuid.UUID | None]:
    if principal.account_type == "regular" and principal.user is not None:
        return principal.user.id, None
    if principal.account_type in ("organisation", "worker") and principal.organisation is not None:
        return None, principal.organisation.id
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Object access is not enabled for this account role",
    )


@router.post("", response_model=ObjectRead, status_code=status.HTTP_201_CREATED)
def create_object_endpoint(
    payload: ObjectCreateRequest,
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
) -> ObjectRead:
    owner_user_id, organisation_id = _require_account_context(principal)
    if payload.revision_of:
        return _revision_from_create(db, principal, owner_user_id, organisation_id, payload)
    target_name = payload.name
    parent_pid = None
    data = ObjectCreate(
        name=target_name,
        status="active",
        owner_user_id=owner_user_id,
        organisation_id=organisation_id,
    )
    try:
        record = create_object(db, data=data)
        try:
            record.grid_view = validate_target(principal.account_type, getattr(data, "grid_view", None))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        record.description = ((payload.description or "").strip() or None)
        for _field, _value in _author_fields(principal).items():
            setattr(record, _field, _value)
        db.flush()
    except Exception:
        db.rollback()
        raise

    lang = (payload.language or "en").strip() or "en"
    try:
        if principal.account_type == "regular" and principal.user is not None:
            phone = require_phone_uid(principal.user.phone, field="phone")
            write_object_placement(
                kind="regular",
                session=db,
                tenant_id=str(principal.user.id),
                account_phone_uid=phone,
                object_id=str(record.id),
                object_name=record.name,
                description=payload.description,
                language=lang,
                author=_author_fields(principal),
                parent_placement_id=parent_pid,
            )
        elif principal.organisation is not None:
            # organisation admin and worker → org phone only (org grid fixed)
            phone = require_phone_uid(principal.organisation.phone, field="phone")
            write_object_placement(
                kind="organisation",
                session=db,
                tenant_id=str(principal.organisation.id),
                account_phone_uid=phone,
                object_id=str(record.id),
                object_name=record.name,
                description=payload.description,
                language=lang,
                author=_author_fields(principal),
                parent_placement_id=parent_pid,
            )
        if principal.account_type == "worker" and principal.organisation is not None:
            from app.services.notification_service import notify
            from app.models.user import User
            from sqlalchemy import select as _select
            org_id = principal.organisation.id
            workers = db.scalars(_select(User.id).where(User.organisation_id == org_id,
                                                        User.account_type == "worker",
                                                        User.status != "pending")).all()
            recipients = [f"org:{org_id}"] + [f"user:{w}" for w in workers
                                              if principal.user is None or w != principal.user.id]
            notify(db, recipients=recipients, kind="commit",
                   params={"who": principal.user.name if principal.user else "A worker", "name": "a record"})
        index_commit(db, principal, record, data)
        db.commit()
    except GridRuleError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc
    except Exception as exc:
        db.rollback()
        logger.exception("grid placement failed: %s", exc)
        raise HTTPException(status_code=503, detail="Could not place the record. Please try again.") from exc

    return record


def _department(user, worker):
    return (getattr(worker, "department", None) or getattr(user, "department", None) or None) if (worker is not None or user is not None) else None


def _author_fields(principal: AuthenticatedPrincipal) -> dict:
    user = principal.user
    if user is None and principal.organisation is not None:
        org = principal.organisation
        return {
            "author_user_id": None,
            "author_name": ((org.display_name or org.business_name or "")[:120]) or None,
            "author_phone": ((org.phone or "")[:32]) or None,
            "author_role": "Admin",
            "author_department": None,
        }
    worker = getattr(principal, "worker", None)
    return {
        "author_user_id": getattr(user, "id", None),
        "author_name": (getattr(user, "name", None) or "")[:120] or None,
        "author_phone": (getattr(user, "phone", None) or "")[:32] or None,
        "author_role": (getattr(worker, "role", None) or None) if worker is not None else None,
        "author_department": _department(user, worker),
    }


def _commit_view(record) -> dict:
    return {
        "id": str(record.id),
        "name": record.name,
        "status": record.status,
        "created_at": record.created_at.isoformat() if record.created_at else None,
        "author_name": record.author_name,
        "author_phone": record.author_phone,
        "author_role": record.author_role,
        "author_department": record.author_department,
        "description": record.description or "",
        "grid_view": getattr(record, "grid_view", "full") or "full",
    }


@router.get("/mine")
def my_commits(principal: AuthenticatedPrincipal = Depends(get_current_principal),
               db: Session = Depends(get_db)):
    from sqlalchemy import select as _select
    user = principal.user
    if user is None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only signed-in people have personal commits")
    rows = db.scalars(_select(ObjectRecord).where(ObjectRecord.author_user_id == user.id)
                      .order_by(ObjectRecord.created_at.desc()).limit(200)).all()
    return {"commits": [_commit_view(r) for r in rows]}


@router.get("/org")
def org_commits(principal: AuthenticatedPrincipal = Depends(get_current_principal),
                db: Session = Depends(get_db)):
    from sqlalchemy import select as _select
    if principal.account_type != "organisation" or principal.organisation is None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Organisation admins only")
    rows = db.scalars(_select(ObjectRecord).where(ObjectRecord.organisation_id == principal.organisation.id)
                      .order_by(ObjectRecord.created_at.desc()).limit(200)).all()
    return {"commits": [_commit_view(r) for r in rows]}


@router.get("/{object_id}/placement")
def placement_rule(
    object_id: uuid.UUID,
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
):
    from sqlalchemy import select as _select
    from app.models.grid import GridEntry
    owner_user_id, organisation_id = _require_account_context(principal)
    record = get_object(db, object_id=object_id, owner_user_id=owner_user_id, organisation_id=organisation_id)
    if record is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Record not found")
    entry = db.scalar(
        _select(GridEntry).where(GridEntry.placement_id == str(object_id))
        .order_by(GridEntry.revision.desc()).limit(1)
    )
    if entry is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="This record has no grid placement yet")
    user = principal.user
    is_author = user is not None and record.author_user_id == user.id
    can_change = is_author or principal.account_type == "organisation"
    return {
        "object_id": str(object_id),
        "name": record.name,
        "rule": entry.access_rule,
        "revision": entry.revision,
        "marker": entry.marker,
        "committer": {"name": entry.author_name, "role": entry.author_role, "department": entry.author_department},
        "editable": entry.access_rule == "mutable" and can_change,
        "can_add_revision": entry.access_rule in ("append_only", "mutable") and can_change,
        "created_at": entry.created_at.isoformat() if entry.created_at else None,
    }


def _when_text() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def _placement_args(principal: AuthenticatedPrincipal) -> dict:
    if principal.account_type == "regular" and principal.user is not None:
        return {"kind": "regular", "tenant_id": str(principal.user.id),
                "account_phone_uid": require_phone_uid(principal.user.phone, field="phone")}
    if principal.organisation is not None:
        return {"kind": "organisation", "tenant_id": str(principal.organisation.id),
                "account_phone_uid": require_phone_uid(principal.organisation.phone, field="phone")}
    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="No grid for this account")


def _latest_entry(db: Session, object_id: uuid.UUID):
    from sqlalchemy import select as _select
    from app.models.grid import GridEntry
    return db.scalar(
        _select(GridEntry).where(GridEntry.placement_id == str(object_id))
        .order_by(GridEntry.revision.desc()).limit(1)
    )


def _change_record(db: Session, principal: AuthenticatedPrincipal, record: ObjectRecord, *, mode: str, text: str):
    """Change a record in place: an addition (append) or a text edit. Same object, same placement."""
    from app.core.grid_rules import revision_marker
    if mode not in ("append", "edit"):
        raise HTTPException(status_code=400, detail="mode must be append or edit")
    latest = _latest_entry(db, record.id)
    if latest is None:
        raise HTTPException(status_code=404, detail="This record has no grid placement yet")
    user = principal.user
    can_change = (user is not None and record.author_user_id == user.id) or principal.account_type == "organisation"
    if not can_change:
        raise HTTPException(status_code=403, detail="Only the author or the organisation admin can change this record")
    if latest.access_rule == "immutable":
        raise HTTPException(status_code=403, detail="This record is locked")
    if mode == "edit" and latest.access_rule != "mutable":
        raise HTTPException(status_code=403, detail="This record is append only: add to it, do not change the existing text")
    text = (text or "").strip()
    if not text:
        raise HTTPException(status_code=400, detail="Write the change first")
    when = _when_text()
    if mode == "append":
        marker_html = f'<p class="rv-mark">{revision_marker("append", when)}</p>'
        new_description = (record.description or "") + marker_html + text
    else:
        new_description = text
    record.description = new_description
    try:
        write_object_placement(
            **_placement_args(principal),
            session=db,
            object_id=str(record.id),
            object_name=record.name,
            description=new_description,
            author=_author_fields(principal),
            parent_placement_id=str(record.id),
            change=mode,
            when_text=when,
        )
    except GridRuleError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    db.commit()
    db.refresh(record)
    return record


def _revision_from_create(db: Session, principal: AuthenticatedPrincipal, owner_user_id, organisation_id, payload):
    try:
        parent_id = uuid.UUID(payload.revision_of)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Unknown record to revise") from exc
    record = get_object(db, object_id=parent_id, owner_user_id=owner_user_id, organisation_id=organisation_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Record not found")
    if payload.name.strip() != record.name:
        raise HTTPException(status_code=400, detail="An addition keeps the record's name")
    return _change_record(db, principal, record, mode="append", text=payload.description or "")


class ChangeRequest(BaseModel):
    description: str = Field(min_length=1, max_length=60000)
    mode: str = "edit"


@router.patch("/{object_id}/description", response_model=ObjectRead)
def change_description(
    object_id: uuid.UUID,
    payload: ChangeRequest,
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
):
    owner_user_id, organisation_id = _require_account_context(principal)
    record = get_object(db, object_id=object_id, owner_user_id=owner_user_id, organisation_id=organisation_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Record not found")
    return _change_record(db, principal, record, mode=payload.mode, text=payload.description)


@router.get("/{object_id}", response_model=ObjectRead)
def get_object_endpoint(
    object_id: uuid.UUID,
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
) -> ObjectRead:
    owner_user_id, organisation_id = _require_account_context(principal)
    record = get_object(
        db,
        object_id=object_id,
        owner_user_id=owner_user_id,
        organisation_id=organisation_id,
    )
    if record is None:
        raise HTTPException(status_code=404, detail="Object not found")
    return record
