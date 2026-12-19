"""Image reader: run OCR on one uploaded image, return lines with confidence and tags by data class.

The reader stores nothing by itself. Saving goes through the normal commit path.
"""

from __future__ import annotations

import base64
import binascii
import io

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
    img.thumbnail((MAX_EDGE, MAX_EDGE))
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
