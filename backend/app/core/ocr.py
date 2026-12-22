"""OCR and text extraction for placed files. Memory-safe RapidOCR with GPU/CPU provider support."""
from __future__ import annotations

import gc
import io
import threading
from app.core.ocr_langs import engine_params, normalise, own_model

MAX_BYTES = 25 * 1024 * 1024
MAX_PAGES = 30
IMAGE_EXT = {"png", "jpg", "jpeg", "tif", "tiff", "bmp", "gif", "webp"}
TEXT_EXT = {
    "txt", "md", "csv", "tsv", "log", "json", "xml", "yaml", "yml", "ini", "cfg", "conf", "env",
    "py", "js", "ts", "jsx", "tsx", "html", "htm", "css", "java", "kt", "c", "h", "cpp", "cs", "go",
    "rs", "rb", "php", "sh", "sql", "swift", "dart", "r", "lua", "toml", "vue", "svelte",
}

_engine_lock = threading.Lock()
_ocr_sem = threading.BoundedSemaphore(1)
_engines: dict[str, object] = {}
_MAX_CACHED_ENGINES = 3

def _ext(name: str) -> str:
    return name.rsplit(".", 1)[-1].lower() if "." in (name or "") else ""

def _gpu_available() -> bool:
    try:
        import onnxruntime as ort
        return "CUDAExecutionProvider" in ort.get_available_providers()
    except Exception:
        return False

def _engine(lang: str = "en"):
    """RapidOCR engine cached by actual model key so languages sharing default never reload ONNX."""
    try:
        from rapidocr_onnxruntime import RapidOCR
    except ImportError:
        return None

    code = normalise(lang)
    cache_key = code if own_model(code) else "default"

    with _engine_lock:
        if cache_key in _engines:
            return _engines[cache_key]

        use_cuda = _gpu_available()
        base_kwargs = {
            "Det.use_cuda": use_cuda,
            "Cls.use_cuda": use_cuda,
            "Rec.use_cuda": use_cuda,
        }
        params = engine_params(code)
        if params:
            base_kwargs.update(params)

        try:
            inst = RapidOCR(params=base_kwargs)
        except Exception:
            inst = RapidOCR()

        if len(_engines) >= _MAX_CACHED_ENGINES:
            oldest = next(iter(_engines))
            if oldest != "default":
                _engines.pop(oldest, None)
                gc.collect()

        _engines[cache_key] = inst
        return inst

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
    if max(img.size) > 2000:
        img.thumbnail((2000, 2000))
    return img.convert("RGB")

def ocr_boxes_pil(img, lang: str = "en") -> list:
    """OCR with bounding boxes, grouped into reading-order rows so an item and its price share a line."""
    import numpy as np

    eng = _engine(lang)
    if eng is None:
        return []
    with _ocr_sem:
        arr = np.array(_prepare(img))
        result, _ = eng(arr)
        del arr
        gc.collect()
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
        items.append({
            "text": text,
            "conf": score,
            "bbox": [round(x0, 1), round(y0, 1), round(x1, 1), round(y1, 1)],
            "yc": 0.5 * (y0 + y1),
        })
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
            "text": " ".join(r["text"] for r in row),
            "confidence": round(conf, 3),
            "low": conf < 0.6,
            "bbox": [
                min(r["bbox"][0] for r in row),
                min(r["bbox"][1] for r in row),
                max(r["bbox"][2] for r in row),
                max(r["bbox"][3] for r in row),
            ],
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
    parts = []
    try:
        for i in range(min(len(pdf), MAX_PAGES)):
            page = pdf[i]
            bitmap = page.render(scale=1.4)
            pil_img = bitmap.to_pil()
            parts.append(_ocr_pil(pil_img, lang))
            pil_img.close()
            bitmap.close()
            page.close()
    finally:
        pdf.close()
        gc.collect()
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

        with Image.open(io.BytesIO(data)) as im:
            return ("image-ocr", _ocr_pil(im, lang))
    if ext in TEXT_EXT or ctype.startswith("text/"):
        return ("text", data.decode("utf-8", errors="replace"))
    return ("none", "")
