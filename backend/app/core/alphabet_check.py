"""Check OCR text against the face's alphabet index (face_spec.json).

Characters with an index in the chosen languages are kept, plus digits and punctuation.
Other letters are replaced by a space and counted, so the unknown set shows what to add to the index.
Other symbols are dropped.
"""

from __future__ import annotations

import json
import re
import unicodedata
from functools import lru_cache
from pathlib import Path

SPEC = Path(__file__).with_name("face_spec.json")
PUNCT = set(".,;:!?()[]{}\"'-/&%@#$*+=<>")


@lru_cache(maxsize=1)
def _spec() -> dict:
    return json.loads(SPEC.read_text(encoding="utf-8"))


@lru_cache(maxsize=64)
def allowed_chars(langs: tuple = ()) -> frozenset:
    out = set()
    for lang, chars in _spec()["letters"].items():
        if langs and lang not in langs:
            continue
        for ch in chars:
            out.add(unicodedata.normalize("NFC", ch))
            out.add(unicodedata.normalize("NFC", ch).lower())
    out.update(str(d) for d in range(10))
    return frozenset(out)


def clean_text(text, langs=None) -> tuple[str, dict]:
    """Returns (cleaned text, unknown letters with counts)."""
    allowed = allowed_chars(tuple(sorted(langs)) if langs else ())
    s = unicodedata.normalize("NFC", str(text or ""))
    kept = []
    unknown: dict = {}
    for ch in s:
        if ch in allowed or ch in PUNCT or ch.isspace():
            kept.append(ch)
        elif ch.isalpha():
            kept.append(" ")
            unknown[ch] = unknown.get(ch, 0) + 1
    cleaned = re.sub(r"[ \t]+", " ", "".join(kept)).strip()
    return cleaned, unknown
