"""Image reader: run OCR on one uploaded image, return lines with confidence and tags by data class.

The reader stores nothing by itself. Saving goes through the normal commit path.
"""

from __future__ import annotations

import base64
import binascii
import io
import posixpath
import zipfile

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.core.authentication import AuthenticatedPrincipal, get_current_principal
from app.core.reader_tags import LABELS, tag_text

router = APIRouter(prefix="/reader", tags=["reader"])
LOW_CONFIDENCE = 0.6
MAX_EDGE = 1600
MAX_BYTES = 12 * 1024 * 1024


class RunRequest(BaseModel):
    data_url: str = Field(min_length=20)


def _decode(data_url: str) -> bytes:
    if "," not in data_url:
        raise HTTPException(status_code=400, detail="Send the image as a data URL")
    head, body = data_url.split(",", 1)
    if not head.startswith("data:image/"):
        raise HTTPException(status_code=400, detail="Only image files can be read")
    try:
        raw = base64.b64decode(body)
    except (binascii.Error, ValueError):
        raise HTTPException(status_code=400, detail="The image data is damaged") from None
    if len(raw) > MAX_BYTES:
        raise HTTPException(status_code=413, detail="The image is too large")
    return raw


@router.post("/run")
def run_reader(payload: RunRequest, principal: AuthenticatedPrincipal = Depends(get_current_principal)):
    from PIL import Image
    import numpy as np
    from app.core.ocr import _engine

    raw = _decode(payload.data_url)
    try:
        img = Image.open(io.BytesIO(raw)).convert("RGB")
    except Exception:
        raise HTTPException(status_code=400, detail="The image could not be opened") from None
    from app.core.ocr import _prepare
    img = _prepare(img)
    result, _ = _engine()(np.array(img))

    lines = []
    for item in result or []:
        text = str(item[1])
        score = float(item[2]) if len(item) > 2 else 0.0
        lines.append({"text": text, "confidence": round(score, 3), "low": score < LOW_CONFIDENCE})
    text_all = "\n".join(line["text"] for line in lines)
    tags = tag_text(text_all)
    return {
        "lines": lines,
        "text": text_all,
        "tags": tags,
        "labels": {k: LABELS.get(k, k) for k in tags},
        "low_count": sum(1 for line in lines if line["low"]),
    }


ARCHIVE_MAX_BYTES = 25 * 1024 * 1024
ARCHIVE_MAX_ENTRIES = 500
ARCHIVE_MAX_UNPACKED = 60 * 1024 * 1024
ARCHIVE_MAX_IMAGES = 20
IMAGE_EXTS = (".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif", ".tif", ".tiff")


class ArchiveRequest(BaseModel):
    data_url: str = Field(min_length=20)


def _safe_name(name: str) -> bool:
    if not name or name.startswith("/") or "\\" in name:
        return False
    norm = posixpath.normpath(name)
    return not (norm.startswith("..") or "/../" in f"/{norm}/")


@router.post("/archive")
def run_archive(payload: ArchiveRequest, principal: AuthenticatedPrincipal = Depends(get_current_principal)):
    from PIL import Image
    import numpy as np
    from app.core.ocr import _engine

    head, _, body = payload.data_url.partition(",")
    if not head.startswith("data:") or not body:
        raise HTTPException(status_code=400, detail="Send the zip as a data URL")
    try:
        raw = base64.b64decode(body)
    except (binascii.Error, ValueError):
        raise HTTPException(status_code=400, detail="The zip data is damaged") from None
    if len(raw) > ARCHIVE_MAX_BYTES:
        raise HTTPException(status_code=413, detail="The zip is larger than 25 MB")
    try:
        zf = zipfile.ZipFile(io.BytesIO(raw))
    except zipfile.BadZipFile:
        raise HTTPException(status_code=400, detail="This is not a zip file") from None

    infos = zf.infolist()
    if len(infos) > ARCHIVE_MAX_ENTRIES:
        raise HTTPException(status_code=413, detail="The zip has more than 500 entries")
    if sum(i.file_size for i in infos) > ARCHIVE_MAX_UNPACKED:
        raise HTTPException(status_code=413, detail="The zip unpacks to more than 60 MB")

    engine = _engine()
    images, code_files, skipped = [], 0, 0
    for info in infos:
        if info.is_dir():
            continue
        name = info.filename
        if not _safe_name(name):
            skipped += 1
            continue
        lower = name.lower()
        if lower.endswith(IMAGE_EXTS):
            images.append(info)
        else:
            code_files += 1

    results = []
    for info in images[:ARCHIVE_MAX_IMAGES]:
        entry = {"file": info.filename, "lines": [], "tags": {}, "labels": {}, "error": "", "data_url": ""}
        try:
            raw_img = zf.read(info)
            ext = info.filename.lower().rsplit('.', 1)[-1]
            mime = {'jpg': 'jpeg', 'tif': 'tiff'}.get(ext, ext)
            entry["data_url"] = "data:image/" + mime + ";base64," + base64.b64encode(raw_img).decode("ascii")
            img = Image.open(io.BytesIO(raw_img)).convert("RGB")
            from app.core.ocr import _prepare
            img = _prepare(img)
            found, _ = engine(np.array(img))
            lines = []
            for item in found or []:
                score = float(item[2]) if len(item) > 2 else 0.0
                lines.append({"text": str(item[1]), "confidence": round(score, 3), "low": score < LOW_CONFIDENCE})
            text_all = "\n".join(l["text"] for l in lines)
            entry["lines"] = lines
            entry["text"] = text_all
            entry["tags"] = tag_text(text_all)
            entry["labels"] = {k: LABELS.get(k, k) for k in entry["tags"]}
            entry["shapes"] = _shape_list(img)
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


class DocumentRequest(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    content_type: str = ""
    data_url: str = Field(min_length=20)


@router.post("/document")
def read_document(payload: DocumentRequest, principal: AuthenticatedPrincipal = Depends(get_current_principal)):
    from app.core.ocr import extract

    head, _, body = payload.data_url.partition(",")
    if not head.startswith("data:") or not body:
        raise HTTPException(status_code=400, detail="Send the file as a data URL")
    try:
        raw = base64.b64decode(body)
    except (binascii.Error, ValueError):
        raise HTTPException(status_code=400, detail="The file data is damaged") from None
    try:
        method, text = extract(payload.name, payload.content_type, raw)
    except Exception:
        raise HTTPException(status_code=422, detail="This file could not be read") from None
    return {"method": method, "text": text or ""}


@router.post("/shapes")
def read_shapes(payload: RunRequest, principal: AuthenticatedPrincipal = Depends(get_current_principal)):
    from PIL import Image
    from app.core.shape_reader import analyse
    from app.core.boards import letter_chain
    from app.core.grid4d import GRID_COLS, identify, start_row

    raw = _decode(payload.data_url)
    try:
        img = Image.open(io.BytesIO(raw)).convert("L")
    except Exception:
        raise HTTPException(status_code=400, detail="The image could not be opened") from None
    img.thumbnail((400, 400))
    w, h = img.size
    px = list(img.getdata())
    dark_objects = sum(px) / len(px) > 127
    flat = [(v < 128) if dark_objects else (v > 127) for v in px]
    mask = [flat[y * w:(y + 1) * w] for y in range(h)]

    from app.core.labels import detect_humans, object_label
    shapes = []
    for s in analyse(mask):
        chain = letter_chain(s["class"], "en")
        row = start_row(len(chain), sum(chain))
        ident = identify(index_chain=chain, row=row, column=chain[0], first_index=chain[0],
                         letter_span=GRID_COLS, replica=0)
        shapes.append({
            "class": s["class"],
            "label": object_label(s["class"])["label"],
            "bbox": s["bbox"],
            "centroid": s["centroid"],
            "area": s["area"],
            "fill": s["fill"],
            "aspect": s["aspect"],
            "identifier": ident,
        })
    from PIL import Image as _Img
    humans = detect_humans(_Img.open(io.BytesIO(raw)).convert("RGB"))
    return {
        "count": len(shapes),
        "shapes": shapes,
        "humans": humans,
    }


def _shape_list(img_rgb):
    """Shapes with their four-axis identifiers, from an RGB PIL image (test path and scrape)."""
    from app.core.shape_reader import analyse
    from app.core.boards import letter_chain
    from app.core.grid4d import GRID_COLS, identify, start_row
    from app.core.labels import object_label
    small = img_rgb.convert("L")
    small.thumbnail((400, 400))
    w, h = small.size
    px = list(small.getdata())
    dark = sum(px) / len(px) > 127
    flat = [(v < 128) if dark else (v > 127) for v in px]
    mask = [flat[y * w:(y + 1) * w] for y in range(h)]
    out = []
    for sh in analyse(mask):
        chain = letter_chain(sh["class"], "en")
        row = start_row(len(chain), sum(chain))
        ident = identify(index_chain=chain, row=row, column=chain[0], first_index=chain[0],
                         letter_span=GRID_COLS, replica=0)
        out.append({"class": sh["class"], "label": object_label(sh["class"])["label"], "bbox": sh["bbox"],
                    "centroid": sh["centroid"], "area": sh["area"], "fill": sh["fill"], "aspect": sh["aspect"],
                    "identifier": ident})
    return out


@router.post("/scrape")
def scrape(payload: RunRequest, principal: AuthenticatedPrincipal = Depends(get_current_principal)):
    import time
    import numpy as np
    from PIL import Image
    from app.core.ocr import _engine, _prepare
    from app.core.labels import detect_humans

    t0 = time.perf_counter()
    raw = _decode(payload.data_url)
    try:
        img = Image.open(io.BytesIO(raw)).convert("RGB")
    except Exception:
        raise HTTPException(status_code=400, detail="The image could not be opened") from None
    t_open = time.perf_counter()

    prepared = _prepare(img)
    t_prep = time.perf_counter()
    found, _ = _engine(payload.lang)(np.array(prepared))
    t_ocr = time.perf_counter()

    lines = []
    for item in found or []:
        score = float(item[2]) if len(item) > 2 else 0.0
        lines.append({"text": str(item[1]), "confidence": round(score, 3), "low": score < LOW_CONFIDENCE})
    text_all = "\n".join(l["text"] for l in lines)
    tags = tag_text(text_all)

    shapes = _shape_list(img)
    t_shape = time.perf_counter()
    humans = detect_humans(img)
    t_end = time.perf_counter()

    return {
        "text": text_all,
        "lines": lines,
        "tags": tags,
        "labels": {k: LABELS.get(k, k) for k in tags},
        "shapes": shapes,
        "humans": humans,
        "timing": {
            "open_ms": round((t_open - t0) * 1000, 1),
            "prepare_ms": round((t_prep - t_open) * 1000, 1),
            "ocr_ms": round((t_ocr - t_prep) * 1000, 1),
            "shapes_ms": round((t_shape - t_ocr) * 1000, 1),
            "humans_ms": round((t_end - t_shape) * 1000, 1),
            "total": round((t_end - t0) * 1000, 1),
        },
    }

