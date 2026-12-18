"""Words for the lookup index: lowercase, Unicode-normalised, no punctuation, no filler words."""

from __future__ import annotations

import re
import unicodedata

FILLER = frozenset({"how", "much", "many", "who", "what", "when", "where", "which", "is", "are", "was", "a", "an", "the", "and", "or", "of", "to", "in", "on", "at", "for", "is", "it",
                    "by", "with", "from", "this", "that", "be", "as", "are", "was", "were", "do", "did"})
MIN_LEN = 2
_WORD = re.compile(r"[^\W_]+")


def words_of(text) -> list[str]:
    s = unicodedata.normalize("NFC", str(text or "")).lower()
    return [w for w in _WORD.findall(s) if len(w) >= MIN_LEN and w not in FILLER]


def plain_text(text) -> str:
    """Strip HTML tags and entities, so markup never becomes index words."""
    import html as _html
    return _html.unescape(re.sub(r"<[^>]+>", " ", str(text or "")))

