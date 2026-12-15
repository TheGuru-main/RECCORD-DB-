"""Script detection for lookup and placement. Pure logic: a name's script picks its board."""

from __future__ import annotations


def detect_language(text) -> str:
    """Arabic, Greek and Cyrillic script pick their boards. Latin script defaults to English.
    Other Latin-script boards (French, Yoruba, Hausa, Igbo, Swahili and so on) are chosen explicitly."""
    for ch in str(text or ""):
        code = ord(ch)
        if 0x0600 <= code <= 0x06FF:
            return "ar"
        if 0x0370 <= code <= 0x03FF:
            return "el"
        if 0x0400 <= code <= 0x04FF:
            return "ru"
    return "en"
