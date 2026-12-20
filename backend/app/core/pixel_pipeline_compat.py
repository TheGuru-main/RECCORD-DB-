"""Compatibility name for the colour fingerprint used by scrape. Delegates to app.core.pixel_grid."""
from __future__ import annotations


def fingerprint_safe(rgb):
    from app.core.pixel_grid import fingerprint
    return fingerprint(rgb)
