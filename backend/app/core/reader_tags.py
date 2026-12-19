"""Data classes for text read from images. Pure logic.

Each class is a pattern. A value is kept when it matches; phone-like digit runs need at least
ten digits. Results are de-duplicated in order of appearance.
"""

from __future__ import annotations

import re

PATTERNS = [
    ("email", re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")),
    ("link", re.compile(r"(?:https?://|www\.)\S+", re.I)),
    ("date", re.compile(
        r"\b\d{1,2}[/.\-]\d{1,2}[/.\-]\d{2,4}\b"
        r"|\b\d{4}-\d{2}-\d{2}\b"
        r"|\b\d{1,2}\s+(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?,?\s+\d{2,4}\b", re.I)),
    ("amount", re.compile(
        r"(?:₦|\$|€|£|NGN|USD|EUR|GBP)\s?\d[\d,]*(?:\.\d{1,2})?"
        r"|\b\d[\d,]*(?:\.\d{1,2})?\s?(?:naira|NGN|USD)\b", re.I)),
    ("percent", re.compile(r"\b\d+(?:\.\d+)?\s?%")),
    ("measure", re.compile(
        r"\b\d+(?:\.\d+)?\s?(?:kg|g|mg|l|ml|cl|cm|mm|km|cups?|bags?|pcs|pieces|units|tins?|bottles?)\b", re.I)),
    ("phone", re.compile(r"\+?\d[\d\s\-]{8,16}\d")),
    ("barcode", re.compile(r"\b\d{8,14}\b")),
    ("code", re.compile(r"\b[A-Z]{2,}[\-_]?\d{2,}[A-Z0-9\-]*\b")),
]

LABELS = {
    "email": "Email", "link": "Link", "date": "Date", "amount": "Amount", "percent": "Percent",
    "measure": "Quantity", "phone": "Phone", "barcode": "Barcode", "code": "Code",
}


def _keep(kind: str, value: str) -> bool:
    if kind == "phone":
        return sum(ch.isdigit() for ch in value) >= 10
    return True


def tag_text(text: str) -> dict:
    """Returns {class: [values]} for every class that matched. Empty classes are left out."""
    out: dict = {}
    for kind, pattern in PATTERNS:
        seen: list = []
        for m in pattern.finditer(text or ""):
            value = m.group(0).strip()
            if value and _keep(kind, value) and value not in seen:
                seen.append(value)
        if seen:
            out[kind] = seen
    return out
