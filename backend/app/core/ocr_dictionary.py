"""Default OCR dictionary, built from the alphabet index.

Each distinct character appears once. Its index is the alphabet index it was first placed at, so no
letter is duplicated for languages that share it (Latin letters used by several languages keep one entry).
Uppercase forms are case variants of the same index. Multi-character tokens (digraphs such as ch, gb)
are not dictionary entries; they are sequences of their characters. Digits and common punctuation map to
their own indices, with punctuation and space on OTHER.
"""

from __future__ import annotations

import importlib.util
import unicodedata
from pathlib import Path

_BOARDS = Path(__file__).with_name("boards.py")
_spec = importlib.util.spec_from_file_location("_boards_for_dictionary", _BOARDS)
b = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(b)

PUNCTUATION = ".,;:!?()[]{}\"'-/&%@#$*+=<>"


def _n(ch: str) -> str:
    return unicodedata.normalize("NFC", ch)


def build() -> list:
    """Returns [(character, index)] sorted by index, one entry per character."""
    entries: dict = {}

    def add(ch: str, idx: int) -> None:
        ch = _n(ch)
        if len(ch) != 1:
            return
        if ch not in entries:
            entries[ch] = idx
        low = ch.lower()
        if low != ch and low not in entries:
            entries[low] = idx
        up = ch.upper()
        if up != ch and len(up) == 1 and up not in entries:
            entries[up] = idx

    for code, spec in b.BOARDS:
        for i, tok in enumerate(spec.split()):
            if len(tok) == 1:
                add(tok, b.BOARD_OFFSETS[code] + i)
    for lang, pairs in b.EXT_INDEX.items():
        for tok, idx in pairs:
            if len(tok) == 1:
                add(tok, idx)
    for d in range(10):
        entries[str(d)] = b.DIGIT_BASE + d
    for ch in PUNCTUATION:
        entries.setdefault(ch, b.OTHER_INDEX)
    entries.setdefault(" ", b.OTHER_INDEX)

    return sorted(entries.items(), key=lambda kv: (kv[1], kv[0]))


def keys_text(items=None) -> str:
    items = items if items is not None else build()
    return "\n".join(ch for ch, _ in items) + "\n"


def charmap(items=None) -> dict:
    items = items if items is not None else build()
    return {ch: idx for ch, idx in items}
