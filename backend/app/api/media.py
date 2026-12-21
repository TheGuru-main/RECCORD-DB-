"""Upload and list binary media under tenant B2 partition."""

from __future__ import annotations

import hashlib

import base64
import logging
import re
import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.authentication import AuthenticatedPrincipal, get_current_principal
from fastapi import BackgroundTasks
from app.core.database import SessionLocal, get_db
from app.models.ocr_job import OcrJob
from app.core.tenant_paths import media_key, organisation_prefix, regular_prefix
from app.services.b2_service import b2_service
from app.services.object_service import get_object
from app.services.permission_service import require_worker_tool

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/media", tags=["media"])


class MediaUploadRequest(BaseModel):
    object_id: str
    filename: str = Field(min_length=1, max_length=255)
    content_type: str = Field(default="application/octet-stream")
    data_base64: str = Field(min_length=1)


def _tenant(principal: AuthenticatedPrincipal) -> tuple[str, str]:
    if principal.account_type == "regular" and principal.user is not None:
        return "regular", str(principal.user.id)
    if principal.account_type in ("organisation", "worker") and principal.organisation is not None:
        return "organisation", str(principal.organisation.id)
    raise HTTPException(status_code=403, detail="Media not enabled for this role")


def _ownership(principal: AuthenticatedPrincipal):
    """Owner filter for get_object: regular = user; org/worker = organisation."""
    if principal.account_type == "regular" and principal.user is not None:
        return principal.user.id, None
    if principal.organisation is not None:
        return None, principal.organisation.id
    return None, None


def _prefix(kind: str, tenant_id: str) -> str:
    return regular_prefix(tenant_id) if kind == "regular" else organisation_prefix(tenant_id)


def _manifest_key(prefix: str, object_id: str) -> str:
    return f"{prefix}/media/{object_id}/manifest.json"


@router.post("/upload")
def upload_media(
    payload: MediaUploadRequest,
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
):
    require_worker_tool(db, principal, "media_upload")
    kind, tenant_id = _tenant(principal)
    owner_user_id, organisation_id = _ownership(principal)

    obj = get_object(
        db,
        object_id=uuid.UUID(payload.object_id),
        owner_user_id=owner_user_id,
        organisation_id=organisation_id,
    )
    if obj is None:
        raise HTTPException(status_code=404, detail="Object not found")

    # strip data-url prefix if present
    raw_b64 = payload.data_base64
    if "," in raw_b64 and raw_b64.strip().startswith("data:"):
        raw_b64 = raw_b64.split(",", 1)[1]
    try:
        body = base64.b64decode(raw_b64)
    except Exception as exc:
        raise HTTPException(status_code=400, detail="invalid base64") from exc

    if len(body) > 8 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="file too large (max 8MB for this endpoint)")

    safe_name = re.sub(r"[^a-zA-Z0-9._-]", "_", payload.filename)[:180]
    file_id = str(uuid.uuid4())[:8]
    stored_name = f"{file_id}_{safe_name}"
    prefix = _prefix(kind, tenant_id)
    key = media_key(prefix, str(obj.id), stored_name)

    ok = b2_service.put_bytes(key, body, content_type=payload.content_type or "application/octet-stream")
    if not ok and b2_service.enabled:
        raise HTTPException(status_code=502, detail="storage upload failed")

    entry = {
        "id": file_id,
        "filename": safe_name,
        "content_type": payload.content_type,
        "key": key,
        "size": len(body),
        "created_at": datetime.now(timezone.utc).isoformat(),
    }

    manifest = b2_service.get_json(_manifest_key(prefix, str(obj.id))) or {
        "object_id": str(obj.id),
        "files": [],
    }
    files = [f for f in manifest.get("files", []) if f.get("id") != file_id]
    files.insert(0, entry)
    manifest["files"] = files[:50]
    b2_service.put_json(_manifest_key(prefix, str(obj.id)), manifest)

    return {"file": entry, "storage": "b2" if b2_service.enabled else "disabled"}


@router.get("/object/{object_id}")
def list_media(
    object_id: str,
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
):
    kind, tenant_id = _tenant(principal)
    owner_user_id, organisation_id = _ownership(principal)
    obj = get_object(
        db,
        object_id=uuid.UUID(object_id),
        owner_user_id=owner_user_id,
        organisation_id=organisation_id,
    )
    if obj is None:
        raise HTTPException(status_code=404, detail="Object not found")

    prefix = _prefix(kind, tenant_id)
    manifest = b2_service.get_json(_manifest_key(prefix, str(obj.id))) or {
        "object_id": object_id,
        "files": [],
    }
    return manifest


@router.get("/object/{object_id}/file")
def get_media_file(
    object_id: str,
    key: str,
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
):
    from fastapi import Response

    kind, tenant_id = _tenant(principal)
    owner_user_id, organisation_id = _ownership(principal)
    obj = get_object(
        db,
        object_id=uuid.UUID(object_id),
        owner_user_id=owner_user_id,
        organisation_id=organisation_id,
    )
    if obj is None:
        raise HTTPException(status_code=404, detail="Object not found")
    manifest = b2_service.get_json(_manifest_key(_prefix(kind, tenant_id), str(obj.id))) or {"files": []}
    entry = next((f for f in manifest.get("files", []) if f.get("key") == key), None)
    if entry is None:
        raise HTTPException(status_code=404, detail="File not found on this object")
    body = b2_service.get_bytes(key)
    if body is None:
        raise HTTPException(status_code=404, detail="File could not be fetched")
    filename = str(entry.get("filename") or "file").replace('"', "")
    return Response(
        content=body,
        media_type=entry.get("content_type") or "application/octet-stream",
        headers={
            "Content-Disposition": f'inline; filename="{filename}"',
            "Cache-Control": "private, max-age=300",
        },
    )


def _run_ocr_jobs(job_ids: list, kind: str, tenant_id: str) -> None:
    import uuid as _uuid
    from datetime import datetime, timezone
    from app.core.ocr import extract
    from app.core.alphabet_check import clean_text
    from app.services.grid_face_service import instance_for
    from app.services.word_index_service import index_document

    for jid in job_ids:
        db = SessionLocal()
        try:
            job = db.get(OcrJob, _uuid.UUID(jid))
            if job is None:
                continue
            job.status = "running"
            db.commit()
            data = b2_service.get_bytes(job.key)
            if data is None:
                raise RuntimeError("file could not be fetched")
            method, text = extract(job.filename, job.content_type, data)
            text, _unknown = clean_text(text)
            if text:
                index_document(db, job.instance_id, job.object_id, text,
                               attachment=hashlib.sha256(job.key.encode("utf-8")).hexdigest()[:32])
            job.method = method
            job.status = "done"
            job.finished_at = datetime.now(timezone.utc)
            db.commit()
        except Exception as exc:
            db.rollback()
            job = db.get(OcrJob, _uuid.UUID(jid))
            if job is not None:
                job.status = "failed"
                job.error = str(exc)[:240]
                job.finished_at = datetime.now(timezone.utc)
                db.commit()
        finally:
            db.close()


@router.post("/object/{object_id}/ocr", status_code=202)
def queue_ocr(
    object_id: str,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
):
    from app.services.grid_face_service import instance_for

    require_worker_tool(db, principal, "media_upload")
    kind, tenant_id = _tenant(principal)
    owner_user_id, organisation_id = _ownership(principal)
    obj = get_object(db, object_id=uuid.UUID(object_id), owner_user_id=owner_user_id,
                     organisation_id=organisation_id)
    if obj is None:
        raise HTTPException(status_code=404, detail="Object not found")
    manifest = b2_service.get_json(_manifest_key(_prefix(kind, tenant_id), str(obj.id))) or {"files": []}
    from app.models.grid import GridEntry
    placed_in = db.scalar(select(GridEntry.instance_id).where(GridEntry.placement_id == obj.id).limit(1))
    instance_id = placed_in or instance_for(db, kind=kind, tenant_id=tenant_id).id
    job_ids = []
    for f in manifest.get("files", []):
        key = f.get("key")
        if not key:
            continue
        if str(f.get("filename") or "").lower().endswith(".wordbud"):
            continue
        already = db.scalar(select(OcrJob.id).where(
            OcrJob.object_id == obj.id, OcrJob.key == key, OcrJob.status.in_(["queued", "done"])))
        if already is not None:
            continue
        job = OcrJob(instance_id=instance_id, object_id=obj.id, key=key,
                     filename=str(f.get("filename") or "file")[:255],
                     content_type=str(f.get("content_type") or "")[:120], status="queued")
        db.add(job)
        db.flush()
        job_ids.append(str(job.id))
    db.commit()
    if job_ids:
        background_tasks.add_task(_run_ocr_jobs, job_ids, kind, str(tenant_id))
    return {"queued": len(job_ids)}


class FileEdit(BaseModel):
    text: str = Field(max_length=2_000_000)


@router.put("/object/{object_id}/file")
def edit_file(
    object_id: str,
    key: str,
    payload: FileEdit,
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
):
    import hashlib
    from datetime import datetime, timezone
    from app.core.ocr import TEXT_EXT
    from app.services.grid_face_service import instance_for
    from app.services.word_index_service import index_document

    kind, tenant_id = _tenant(principal)
    owner_user_id = principal.user.id if principal.account_type == "regular" else None
    organisation_id = principal.organisation.id if principal.account_type == "organisation" else None
    obj = get_object(db, object_id=uuid.UUID(object_id), owner_user_id=owner_user_id,
                     organisation_id=organisation_id)
    if obj is None:
        raise HTTPException(status_code=404, detail="Object not found")

    inst = instance_for(db, kind=kind, tenant_id=tenant_id)
    from sqlalchemy import select as _select
    from app.models.grid import GridEntry
    entry_rule = db.scalar(
        _select(GridEntry.access_rule)
        .where(GridEntry.placement_id == str(obj.id))
        .order_by(GridEntry.revision.desc())
        .limit(1)
    ) or inst.access_rule
    if entry_rule != "mutable":
        raise HTTPException(status_code=403, detail="This grid is not mutable. Commit a new revision instead.")

    is_author = principal.user is not None and getattr(obj, "author_user_id", None) == principal.user.id
    is_org_admin = principal.account_type == "organisation"
    if not (is_author or is_org_admin):
        raise HTTPException(status_code=403, detail="Only the author or the organisation admin can edit this file")

    prefix = _prefix(kind, tenant_id)
    manifest_key = _manifest_key(prefix, str(obj.id))
    manifest = b2_service.get_json(manifest_key) or {"files": []}
    entry = next((f for f in manifest.get("files", []) if f.get("key") == key), None)
    if entry is None:
        raise HTTPException(status_code=404, detail="File not found on this object")
    ctype = str(entry.get("content_type") or "")
    ext = str(entry.get("filename") or "").rsplit(".", 1)[-1].lower()
    if not (ctype.startswith("text/") or ext in TEXT_EXT):
        raise HTTPException(status_code=400, detail="Only text and code files can be edited")

    now = datetime.now(timezone.utc)
    stamp = now.strftime("%Y%m%dT%H%M%S")
    old = b2_service.get_bytes(key)
    history = list(entry.get("history") or [])
    if old is not None:
        rev_key = f"{key}.rev-{stamp}"
        if b2_service.put_bytes(rev_key, old, content_type=ctype or "application/octet-stream"):
            history.append({"key": rev_key, "at": now.isoformat(), "by": str(principal.user.id) if principal.user else None})
    body = payload.text.encode("utf-8")
    if not b2_service.put_bytes(key, body, content_type=ctype or "text/plain; charset=utf-8"):
        raise HTTPException(status_code=502, detail="The file could not be saved")

    entry["size"] = len(body)
    entry["updated_at"] = now.isoformat()
    entry["history"] = history[-50:]
    b2_service.put_json(manifest_key, manifest)

    attachment = hashlib.sha256(key.encode("utf-8")).hexdigest()[:32]
    index_document(db, inst.id, obj.id, payload.text, attachment=attachment)
    db.commit()
    return {"status": "saved", "revisions": len(entry["history"])}

