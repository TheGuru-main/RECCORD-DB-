"""OCR and text extraction for placed files. RapidOCR per language on Render's free Python runtime."""
from __future__ import annotations

import io
from functools import lru_cache

from app.core.ocr_langs import engine_params, normalise

MAX_BYTES = 25 * 1024 * 1024
MAX_PAGES = 30
IMAGE_EXT = {"png", "jpg", "jpeg", "tif", "tiff", "bmp", "gif", "webp"}
TEXT_EXT = {"txt", "md", "csv", "tsv", "log", "json", "xml", "yaml", "yml", "ini", "cfg", "conf", "env",
            "py", "js", "ts", "jsx", "tsx", "html", "htm", "css", "java", "kt", "c", "h", "cpp", "cs", "go",
            "rs", "rb", "php", "sh", "sql", "swift", "dart", "r", "lua", "toml", "vue", "svelte"}


def _ext(name: str) -> str:
    return name.rsplit(".", 1)[-1].lower() if "." in (name or "") else ""


@lru_cache(maxsize=16)
def _engine(lang: str = "en"):
    """RapidOCR for one language: its own recognition model when installed, otherwise the default engine."""
    from rapidocr_onnxruntime import RapidOCR
    params = engine_params(normalise(lang))
    if params:
        try:
            return RapidOCR(params=params)
        except Exception:
            pass
    return RapidOCR()


def _prepare(img):
    from PIL import Image, ImageFilter, ImageOps
    img = img.convert("L")
    w, h = img.size
    short = max(1, min(w, h))
    if short < 1000:
        scale = 1000 / short
        img = img.resize((int(w * scale), int(h * scale)), Image.LANCZOS)
    img = ImageOps.autocontrast(img, cutoff=1)
    img = img.filter(ImageFilter.SHARPEN)
    if max(img.size) > 2400:
        img.thumbnail((2400, 2400))
    return img.convert("RGB")


def ocr_boxes_pil(img, lang: str = "en") -> list:
    """OCR with bounding boxes, grouped into reading-order rows so an item and its price share a line."""
    import numpy as np
    result, _ = _engine(lang)(np.array(_prepare(img)))
    if not result:
        return []
    items, heights = [], []
    for item in result:
        box = item[0]
        text = str(item[1]).strip()
        score = float(item[2]) if len(item) > 2 else 0.0
        if not text:
            continue
        xs = [float(p[0]) for p in box]
        ys = [float(p[1]) for p in box]
        x0, y0, x1, y1 = min(xs), min(ys), max(xs), max(ys)
        heights.append(max(1.0, y1 - y0))
        items.append({"text": text, "conf": score,
                      "bbox": [round(x0, 1), round(y0, 1), round(x1, 1), round(y1, 1)],
                      "yc": 0.5 * (y0 + y1)})
    if not items:
        return []
    heights.sort()
    tol = max(6.0, heights[len(heights) // 2] * 0.55)
    items.sort(key=lambda r: (r["yc"], r["bbox"][0]))
    rows = []
    for it in items:
        if rows and abs(it["yc"] - rows[-1][0]["yc"]) <= tol:
            rows[-1].append(it)
        else:
            rows.append([it])
    lines = []
    for row in rows:
        row.sort(key=lambda r: r["bbox"][0])
        conf = sum(r["conf"] for r in row) / len(row)
        lines.append({
            "text": "  ".join(r["text"] for r in row),
            "confidence": round(conf, 3),
            "low": conf < 0.6,
            "bbox": [min(r["bbox"][0] for r in row), min(r["bbox"][1] for r in row),
                     max(r["bbox"][2] for r in row), max(r["bbox"][3] for r in row)],
            "cells": [r["text"] for r in row],
        })
    return lines


def _ocr_pil(img, lang: str = "en") -> str:
    return "\n".join(line["text"] for line in ocr_boxes_pil(img, lang=lang))


def _pdf_text(data: bytes) -> str:
    from pypdf import PdfReader
    reader = PdfReader(io.BytesIO(data))
    return " ".join((p.extract_text() or "") for p in reader.pages[:MAX_PAGES]).strip()


def _pdf_ocr(data: bytes, lang: str = "en") -> str:
    import pypdfium2 as pdfium
    pdf = pdfium.PdfDocument(data)
    parts = [_ocr_pil(pdf[i].render(scale=1.6).to_pil(), lang) for i in range(min(len(pdf), MAX_PAGES))]
    return "\n".join(parts).strip()


def _docx_text(data: bytes) -> str:
    from docx import Document
    doc = Document(io.BytesIO(data))
    parts = [p.text for p in doc.paragraphs]
    for table in doc.tables:
        for row in table.rows:
            parts.append(" ".join(c.text for c in row.cells))
    return "\n".join(parts).strip()


def extract(name: str, content_type: str, data: bytes, lang: str = "en") -> tuple:
    """Returns (method, text). The language selects the OCR model for scanned pages and images."""
    if len(data) > MAX_BYTES:
        return ("skipped-too-large", "")
    ext = _ext(name)
    ctype = (content_type or "").lower()
    if ext == "pdf" or ctype == "application/pdf":
        text = _pdf_text(data)
        if text:
            return ("pdf-text", text)
        return ("pdf-ocr", _pdf_ocr(data, lang))
    if ext == "docx":
        return ("docx", _docx_text(data))
    if ext in IMAGE_EXT or ctype.startswith("image/"):
        from PIL import Image
        return ("image-ocr", _ocr_pil(Image.open(io.BytesIO(data)), lang))
    if ext in TEXT_EXT or ctype.startswith("text/"):
        return ("text", data.decode("utf-8", errors="replace"))
    return ("none", "")
