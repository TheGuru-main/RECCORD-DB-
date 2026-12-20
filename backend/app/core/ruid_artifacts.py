"""Ruid artifacts: the 700-colour palette, contrast metadata, colour mixing, and the identifier spec. Pure logic.

Palette: 35 hues x 5 saturations x 4 lightnesses = 700 colours, in a fixed order. Each colour also carries its
WCAG relative luminance and its contrast ratio against white and against black. Neutrals (black, dark grey,
light grey, white) are added after the 700 so the reading subset has the tones that high-contrast text needs.
Reading subset: colours whose contrast with white or black is at least 4.5 (WCAG AA for body text).
"""

from __future__ import annotations

import colorsys

HUES = 35
SATURATIONS = (0.35, 0.5, 0.65, 0.8, 0.95)
LIGHTNESSES = (0.25, 0.45, 0.65, 0.85)
NEUTRALS = (
    ("black", "#000000"), ("near-black", "#101010"), ("dark", "#2b2b2b"), ("dark-grey", "#505050"),
    ("mid-grey", "#808080"), ("light-grey", "#c0c0c0"), ("light", "#e8e8e8"), ("white", "#ffffff"),
)
READING_MIN = 4.5


def _lin(c: int) -> float:
    v = c / 255
    return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4


def luminance(rgb) -> float:
    r, g, b = rgb
    return 0.2126 * _lin(r) + 0.7152 * _lin(g) + 0.0722 * _lin(b)


def contrast(a, b) -> float:
    la, lb = luminance(a), luminance(b)
    hi, lo = max(la, lb), min(la, lb)
    return round((hi + 0.05) / (lo + 0.05), 3)


def _hex(rgb) -> str:
    return "#%02x%02x%02x" % tuple(rgb)


def _entry(index: int, name: str, rgb) -> dict:
    return {
        "index": index,
        "name": name,
        "hex": _hex(rgb),
        "rgb": list(rgb),
        "luminance": round(luminance(rgb), 4),
        "contrast_white": contrast(rgb, (255, 255, 255)),
        "contrast_black": contrast(rgb, (0, 0, 0)),
        "reading": contrast(rgb, (255, 255, 255)) >= READING_MIN or contrast(rgb, (0, 0, 0)) >= READING_MIN,
    }


def palette() -> list:
    out = []
    for h in range(HUES):
        hue = h / HUES
        for s in SATURATIONS:
            for l in LIGHTNESSES:
                r, g, b = colorsys.hls_to_rgb(hue, l, s)
                rgb = (round(r * 255), round(g * 255), round(b * 255))
                out.append(_entry(len(out), f"h{h:02d}-s{int(s*100):02d}-l{int(l*100):02d}", rgb))
    for name, hx in NEUTRALS:
        rgb = tuple(int(hx[i:i + 2], 16) for i in (1, 3, 5))
        out.append(_entry(len(out), name, rgb))
    return out


def reading_subset(p: list | None = None) -> list:
    return [c for c in (p if p is not None else palette()) if c["reading"]]


def mix(a, b) -> list:
    return [round((x + y) / 2) for x, y in zip(a, b)]


def mix_hex(a: str, b: str) -> str:
    def rgb(h):
        return [int(h[i:i + 2], 16) for i in (1, 3, 5)]
    return _hex(mix(rgb(a), rgb(b)))


AXES = ("position", "text", "shape", "colour", "angles", "lines", "curves")
JOB_WEIGHTS = {
    "scrape": {"position": 0.20, "text": 0.40, "shape": 0.15, "colour": 0.15, "angles": 0.05, "lines": 0.03, "curves": 0.02},
    "test": {"position": 0.20, "text": 0.40, "shape": 0.15, "colour": 0.15, "angles": 0.05, "lines": 0.03, "curves": 0.02},
    "shape": {"position": 0.10, "text": 0.10, "shape": 0.40, "colour": 0.05, "angles": 0.15, "lines": 0.10, "curves": 0.10},
    "pixel": {"position": 0.20, "text": 0.05, "shape": 0.05, "colour": 0.60, "angles": 0.05, "lines": 0.03, "curves": 0.02},
}


def identifier_spec() -> dict:
    """Mirrors app.core.grid4d (its source of truth). Kept here so this artifact builds without the app package."""
    return {
        "name": "Ruid",
        "axes": list(AXES),
        "weights": JOB_WEIGHTS,
        "note": "Mirrors app.core.grid4d. The four-dimensional formula supplied by the owner is not yet integrated.",
    }
