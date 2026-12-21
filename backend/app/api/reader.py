"""Reader endpoints: single-image reads, documents, zips, pixel fingerprints and background jobs."""

from __future__ import annotations

import base64
import binascii
import io
import posixpath
import zipfile

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.core import jobs
from app.core.authentication import AuthenticatedPrincipal, get_current_principal
from app.core.scrape import scrape_pil

router = APIRouter(prefix="/reader", tags=["reader"])
MAX_BYTES = 12 * 1024 * 1024
ARCHIVE_MAX_BYTES = 25 * 1024 * 1024
ARCHIVE_MAX_ENTRIES = 500
ARCHIVE_MAX_UNPACKED = 60 * 1024 * 1024
ARCHIVE_MAX_IMAGES = 20
IMAGE_EXTS = (".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif", ".tif", ".tiff")


class RunRequest(BaseModel):
    data_url: str = Field(min_length=20)
    lang: str = Field(default="en", max_length=8)


class DocumentRequest(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    content_type: str = ""
    data_url: str = Field(min_length=20)
    lang: str = Field(default="en", max_length=8)


class ArchiveRequest(BaseModel):
    data_url: str = Field(min_length=20)
    lang: str = Field(default="en", max_length=8)


class PixelRequest(BaseModel):
    data_url: str = Field(min_length=20)
    name: str = Field(default="", max_length=255)


class PixelMatchRequest(BaseModel):
    first: str = Field(min_length=20)
    second: str = Field(min_length=20)


class JobItem(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    content_type: str = ""
    data_url: str = Field(min_length=20)


class JobCreate(BaseModel):
    items: list[JobItem] = Field(max_length=100)
    langs: list[str] = Field(default_factory=lambda: ["en"], max_length=10)
    mode: str = Field(default="full", max_length=8)


def _decode(data_url: str, limit: int = MAX_BYTES) -> bytes:
    head, _, body = (data_url or "").partition(",")
    if not head.startswith("data:") or not body:
        raise HTTPException(status_code=400, detail="Send the file as a data URL")
    try:
        raw = base64.b64decode(body)
    except (binascii.Error, ValueError):
        raise HTTPException(status_code=400, detail="The file data is damaged") from None
    if len(raw) > limit:
        raise HTTPException(status_code=413, detail="The file is too large")
    return raw


def _open(raw: bytes):
    from PIL import Image
    try:
        img = Image.open(io.BytesIO(raw))
        img.thumbnail((2400, 2400))
        return img.convert("RGB")
    except Exception:
        raise HTTPException(status_code=400, detail="The image could not be opened") from None


def _user_key(principal: AuthenticatedPrincipal) -> str:
    """The account's phone UID: the organisation's for organisation and worker accounts, the user's otherwise."""
    org = getattr(principal, "organisation", None)
    if principal.account_type in ("organisation", "worker") and org is not None:
        return org.phone
    return principal.user.phone


def _store():
    from app.api.media import b2_service
    return jobs.Store(b2_service)


def _safe_name(name: str) -> bool:
    if not name or name.startswith("/") or "\\" in name:
        return False
    norm = posixpath.normpath(name)
    return not (norm.startswith("..") or "/../" in f"/{norm}/")


@router.get("/languages")
def languages(principal: AuthenticatedPrincipal = Depends(get_current_principal)):
    from app.core.ocr_langs import language_list
    return {"languages": language_list()}


@router.post("/run")
def run_text(payload: RunRequest, principal: AuthenticatedPrincipal = Depends(get_current_principal)):
    import numpy as np
    from app.core.ocr import _engine, _prepare
    from app.core.reader_tags import tag_text, LABELS
    img = _open(_decode(payload.data_url))
    found, _ = _engine(payload.lang)(np.array(_prepare(img)))
    lines = []
    for item in found or []:
        score = float(item[2]) if len(item) > 2 else 0.0
        lines.append({"text": str(item[1]), "confidence": round(score, 3), "low": score < 0.6})
    text = "\n".join(l["text"] for l in lines)
    tags = tag_text(text)
    return {"lines": lines, "text": text, "tags": tags, "labels": {k: LABELS.get(k, k) for k in tags}}


@router.post("/scrape")
def scrape(payload: RunRequest, principal: AuthenticatedPrincipal = Depends(get_current_principal)):
    return scrape_pil(_open(_decode(payload.data_url)), payload.lang, job="scrape")


@router.post("/document")
def document(payload: DocumentRequest, principal: AuthenticatedPrincipal = Depends(get_current_principal)):
    from app.core.ocr import extract
    raw = _decode(payload.data_url, ARCHIVE_MAX_BYTES)
    try:
        method, text = extract(payload.name, payload.content_type, raw, payload.lang)
    except Exception:
        raise HTTPException(status_code=422, detail="This file could not be read") from None
    return {"method": method, "text": text or ""}


@router.post("/archive")
def archive(payload: ArchiveRequest, principal: AuthenticatedPrincipal = Depends(get_current_principal)):
    raw = _decode(payload.data_url, ARCHIVE_MAX_BYTES)
    try:
        zf = zipfile.ZipFile(io.BytesIO(raw))
    except zipfile.BadZipFile:
        raise HTTPException(status_code=400, detail="This is not a zip file") from None
    infos = zf.infolist()
    if len(infos) > ARCHIVE_MAX_ENTRIES:
        raise HTTPException(status_code=413, detail="The zip has more than 500 entries")
    if sum(i.file_size for i in infos) > ARCHIVE_MAX_UNPACKED:
        raise HTTPException(status_code=413, detail="The zip unpacks to more than 60 MB")
    images, code_files, skipped = [], 0, 0
    for info in infos:
        if info.is_dir():
            continue
        if not _safe_name(info.filename):
            skipped += 1
            continue
        if info.filename.lower().endswith(IMAGE_EXTS):
            images.append(info)
        else:
            code_files += 1
    results = []
    for info in images[:ARCHIVE_MAX_IMAGES]:
        entry = {"file": info.filename, "error": "", "data_url": "", "pages": []}
        try:
            raw_img = zf.read(info)
            ext = info.filename.lower().rsplit(".", 1)[-1]
            mime = {"jpg": "jpeg", "tif": "tiff"}.get(ext, ext)
            entry["data_url"] = "data:image/" + mime + ";base64," + base64.b64encode(raw_img).decode("ascii")
            entry["pages"] = [{"page": 0, **scrape_pil(_open(raw_img), payload.lang, job="test")}]
        except HTTPException:
            entry["error"] = "This image could not be read"
        except Exception:
            entry["error"] = "This image could not be read"
        results.append(entry)
    return {
        "entries": len(infos),
        "images_found": len(images),
        "images_read": len(results),
        "code_and_other_files": code_files,
        "skipped_unsafe_paths": skipped,
        "results": results,
    }


@router.post("/pixel")
def pixel(payload: PixelRequest, principal: AuthenticatedPrincipal = Depends(get_current_principal)):
    from app.core.pixel_grid import fingerprint, placement
    img = _open(_decode(payload.data_url))
    return {"fingerprint": fingerprint(img), "placement": placement(payload.name)}


@router.post("/pixel/match")
def pixel_match(payload: PixelMatchRequest, principal: AuthenticatedPrincipal = Depends(get_current_principal)):
    from app.core.pixel_grid import compare, fingerprint
    a = fingerprint(_open(_decode(payload.first)))
    b = fingerprint(_open(_decode(payload.second)))
    return {"score": compare(a, b)}


@router.post("/jobs")
def create_job(payload: JobCreate, principal: AuthenticatedPrincipal = Depends(get_current_principal)):
    try:
        job_id = jobs.create(_store(), _user_key(principal), [i.model_dump() for i in payload.items], payload.langs, payload.mode if payload.mode in ("text", "shape", "full") else "full")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"id": job_id}


@router.get("/jobs")
def list_jobs(principal: AuthenticatedPrincipal = Depends(get_current_principal)):
    return {"jobs": jobs.list_jobs(_store(), _user_key(principal))}


@router.get("/jobs/{job_id}")
def get_job(job_id: str, have: str = "", principal: AuthenticatedPrincipal = Depends(get_current_principal)):
    have_set = {int(x) for x in have.split(",") if x.strip().isdigit()}
    snap = jobs.snapshot(_store(), _user_key(principal), job_id, have_set)
    if snap is None:
        raise HTTPException(status_code=404, detail="Job not found")
    return snap


@router.get("/jobs/{job_id}/items/{idx}")
def get_item(job_id: str, idx: int, principal: AuthenticatedPrincipal = Depends(get_current_principal)):
    doc = jobs.item_result(_store(), _user_key(principal), job_id, idx)
    if doc is None:
        raise HTTPException(status_code=404, detail="Result not found")
    return doc


@router.post("/jobs/{job_id}/cancel")
def cancel_job(job_id: str, principal: AuthenticatedPrincipal = Depends(get_current_principal)):
    if not jobs.cancel(_store(), _user_key(principal), job_id):
        raise HTTPException(status_code=404, detail="Job not found")
    return {"status": "cancelling"}


@router.post("/jobs/{job_id}/resume")
def resume_job(job_id: str, principal: AuthenticatedPrincipal = Depends(get_current_principal)):
    if not jobs.resume(_store(), _user_key(principal), job_id):
        raise HTTPException(status_code=404, detail="Job not found")
    return {"status": "resumed"}


class CellWindowRequest(BaseModel):
    data_url: str = Field(min_length=20)
    row0: int = Field(ge=0, le=64)
    row1: int = Field(ge=1, le=64)
    col0: int = Field(ge=0, le=1331)
    col1: int = Field(ge=1, le=1331)


@router.post("/cells/summary")
def cells_summary(payload: RunRequest, principal: AuthenticatedPrincipal = Depends(get_current_principal)):
    from app.core.cell_grid import summary
    return summary(_open(_decode(payload.data_url)))


@router.post("/cells/window")
def cells_window(payload: CellWindowRequest, principal: AuthenticatedPrincipal = Depends(get_current_principal)):
    from app.core.cell_grid import window
    if payload.row1 <= payload.row0 or payload.col1 <= payload.col0:
        raise HTTPException(status_code=400, detail="The window is empty")
    try:
        return window(_open(_decode(payload.data_url)), payload.row0, payload.row1, payload.col0, payload.col1)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
