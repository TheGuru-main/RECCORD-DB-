"""OCR and text extraction for placed files. RapidOCR and pypdfium2 run on Render's free Python runtime."""

from __future__ import annotations

import io
from functools import lru_cache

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
    from app.core.ocr_langs import engine_params, normalise
    params = engine_params(normalise(lang))
    if params:
        try:
            return RapidOCR(params=params)
        except Exception:
            pass
    return RapidOCR()


def _prepare(img):
    """Grey, enlarge small or blurry images, stretch contrast, sharpen. Keeps memory bounded."""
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


def _ocr_pil(img, lang: str = "en") -> str:
    import numpy as np
    img = _prepare(img)
    result, _ = _engine(lang)(np.array(img))
    if not result:
        return ""
    return "\n".join(item[1] for item in result)


def _pdf_text(data: bytes) -> str:
    from pypdf import PdfReader
    reader = PdfReader(io.BytesIO(data))
    return " ".join((p.extract_text() or "") for p in reader.pages[:MAX_PAGES]).strip()


def _pdf_ocr(data: bytes, lang: str = "en") -> str:
    import pypdfium2 as pdfium
    pdf = pdfium.PdfDocument(data)
    parts = []
    for i in range(min(len(pdf), MAX_PAGES)):
        parts.append(_ocr_pil(pdf[i].render(scale=1.6).to_pil(), lang))
    return "\n".join(parts).strip()


def _docx_text(data: bytes) -> str:
    from docx import Document
    doc = Document(io.BytesIO(data))
    parts = [p.text for p in doc.paragraphs]
    for table in doc.tables:
        for row in table.rows:
            parts.append(" ".join(c.text for c in row.cells))
    return "\n".join(parts).strip()


def extract(name: str, content_type: str, data: bytes, lang: str = "en") -> tuple[str, str]:
    """Returns (method, text). Method is 'none' when the file has no readable text."""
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
