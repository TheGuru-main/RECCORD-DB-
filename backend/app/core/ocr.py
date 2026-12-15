"""OCR and text extraction for placed files. Tesseract and poppler are installed in the Docker image."""

from __future__ import annotations

import io
import shutil
import subprocess
import tempfile
from pathlib import Path

OCR_LANGS = "eng+fra+ara+ell+rus+por"
MAX_BYTES = 25 * 1024 * 1024
MAX_PAGES = 30
TIMEOUT = 90
IMAGE_EXT = {"png", "jpg", "jpeg", "tif", "tiff", "bmp", "gif", "webp"}
TEXT_EXT = {"txt", "md", "csv", "tsv", "log", "json", "xml", "yaml", "yml", "ini", "cfg", "conf", "env",
            "py", "js", "ts", "jsx", "tsx", "html", "htm", "css", "java", "kt", "c", "h", "cpp", "cs", "go",
            "rs", "rb", "php", "sh", "sql", "swift", "dart", "r", "lua", "toml", "vue", "svelte"}


def _ext(name: str) -> str:
    return name.rsplit(".", 1)[-1].lower() if "." in (name or "") else ""


def tesseract_ready() -> bool:
    return shutil.which("tesseract") is not None


def _ocr_image(path: Path) -> str:
    out = subprocess.run(["tesseract", str(path), "stdout", "-l", OCR_LANGS],
                         capture_output=True, text=True, timeout=TIMEOUT)
    return out.stdout


def _pdf_text(data: bytes) -> str:
    from pypdf import PdfReader
    reader = PdfReader(io.BytesIO(data))
    return " ".join((p.extract_text() or "") for p in reader.pages[:MAX_PAGES]).strip()


def _pdf_ocr(data: bytes) -> str:
    if not shutil.which("pdftoppm"):
        return ""
    with tempfile.TemporaryDirectory() as d:
        src = Path(d) / "in.pdf"
        src.write_bytes(data)
        subprocess.run(["pdftoppm", "-r", "200", "-l", str(MAX_PAGES), "-png", str(src), str(Path(d) / "page")],
                       check=True, timeout=TIMEOUT * 4)
        parts = [_ocr_image(p) for p in sorted(Path(d).glob("page*.png"))]
        return "\n".join(parts).strip()


def _docx_text(data: bytes) -> str:
    from docx import Document
    doc = Document(io.BytesIO(data))
    parts = [p.text for p in doc.paragraphs]
    for table in doc.tables:
        for row in table.rows:
            parts.append(" ".join(c.text for c in row.cells))
    return "\n".join(parts).strip()


def extract(name: str, content_type: str, data: bytes) -> tuple[str, str]:
    """Returns (method, text). Method is 'none' when the file has no readable text."""
    if len(data) > MAX_BYTES:
        return ("skipped-too-large", "")
    ext = _ext(name)
    ctype = (content_type or "").lower()
    if ext == "pdf" or ctype == "application/pdf":
        text = _pdf_text(data)
        if text:
            return ("pdf-text", text)
        if tesseract_ready():
            return ("pdf-ocr", _pdf_ocr(data))
        return ("none", "")
    if ext == "docx":
        return ("docx", _docx_text(data))
    if ext in IMAGE_EXT or ctype.startswith("image/"):
        if not tesseract_ready():
            return ("none", "")
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / ("in." + (ext or "png"))
            p.write_bytes(data)
            return ("image-ocr", _ocr_image(p))
    if ext in TEXT_EXT or ctype.startswith("text/"):
        return ("text", data.decode("utf-8", errors="replace"))
    return ("none", "")
