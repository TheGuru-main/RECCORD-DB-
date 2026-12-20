"""Pixel grid: 8x8 colour and contrast fingerprint, 708-palette histogram, and GSP placement for images.

Pure logic plus Pillow. Palette matching uses a quantised lookup cache (32 levels per channel), so each
distinct colour is matched once. Placement uses the grid's start-row rule on the image's label.
"""
from __future__ import annotations

import math
from functools import lru_cache
from typing import Any

from app.core.boards import letter_chain
from app.core.grid4d import GRID_COLS, GRID_ROWS, start_row
from app.core.ruid_artifacts import luminance, palette

FP_ROWS = 8
FP_COLS = 8
WORK = 64

_PALETTE = palette()
_PALETTE_RGB = [tuple(c["rgb"]) for c in _PALETTE]
_PALETTE_LEN = len(_PALETTE_RGB)


def _redmean(c1, c2) -> float:
    rmean = 0.5 * (c1[0] + c2[0])
    dr, dg, db = c1[0] - c2[0], c1[1] - c2[1], c1[2] - c2[2]
    return math.sqrt((2.0 + rmean / 256.0) * dr * dr + 4.0 * dg * dg + (2.0 + (255.0 - rmean) / 256.0) * db * db)


@lru_cache(maxsize=32768)
def _nearest_quantised(q: tuple) -> int:
    centre = (q[0] * 8 + 4, q[1] * 8 + 4, q[2] * 8 + 4)
    best, best_d = 0, float("inf")
    for i, p in enumerate(_PALETTE_RGB):
        d = _redmean(centre, p)
        if d < best_d:
            best_d, best = d, i
    return best


def nearest_palette_index(rgb) -> int:
    return _nearest_quantised((int(rgb[0]) >> 3, int(rgb[1]) >> 3, int(rgb[2]) >> 3))


def placement(name: str, language: str = "en") -> dict[str, Any]:
    label = ((name or "").strip() or "image")[:80]
    chain = letter_chain(label, language) or [0]
    row = start_row(len(label), sum(chain))
    col = chain[0] % GRID_COLS
    return {
        "label": label,
        "row": row,
        "col": col,
        "cell_index": (row - 1) * GRID_COLS + col,
        "grid": [GRID_ROWS, GRID_COLS],
    }


def fingerprint(img_rgb) -> dict[str, Any]:
    rgb = img_rgb.convert("RGB").resize((WORK, WORK))
    raw = list(rgb.getdata())
    block = WORK // FP_COLS
    cells: list[list[float]] = []
    hist = [0.0] * _PALETTE_LEN
    all_lums: list[float] = []
    for gy in range(FP_ROWS):
        for gx in range(FP_COLS):
            rs, gs, bs, lums = [], [], [], []
            for py in range(gy * block, (gy + 1) * block):
                off = py * WORK
                for px in range(gx * block, (gx + 1) * block):
                    r, g, b = raw[off + px]
                    rs.append(r)
                    gs.append(g)
                    bs.append(b)
                    lum = luminance((r, g, b))
                    lums.append(lum)
                    all_lums.append(lum)
                    hist[nearest_palette_index((r, g, b))] += 1.0
            n = float(len(rs)) or 1.0
            mean_lum = sum(lums) / n
            rms_c = math.sqrt(sum((v - mean_lum) ** 2 for v in lums) / n)
            cells.append([
                round(1.0 - mean_lum, 5),
                round(min(1.0, rms_c * 2.0), 5),
                round(sum(rs) / (255.0 * n), 5),
                round(sum(gs) / (255.0 * n), 5),
                round(sum(bs) / (255.0 * n), 5),
            ])
    total = float(WORK * WORK) or 1.0
    norm_hist = [round(v / total, 6) for v in hist]
    dominant = max(range(_PALETTE_LEN), key=lambda i: hist[i])
    lmin, lmax = min(all_lums), max(all_lums)
    michelson = (lmax - lmin) / (lmax + lmin) if (lmax + lmin) > 0 else 0.0
    mean_all = sum(all_lums) / total
    rms_all = math.sqrt(sum((v - mean_all) ** 2 for v in all_lums) / total)
    return {
        "rows": FP_ROWS,
        "cols": FP_COLS,
        "cells": cells,
        "palette_hist": norm_hist,
        "dominant_palette": dominant,
        "dominant_hex": _PALETTE[dominant]["hex"],
        "contrast": {"michelson": round(michelson, 5), "rms": round(rms_all, 5)},
    }


def compare(fp_a: dict[str, Any], fp_b: dict[str, Any]) -> float:
    ca, cb = fp_a.get("cells") or [], fp_b.get("cells") or []
    if not ca or not cb or len(ca) != len(cb):
        return 0.0
    spatial = sum(
        max(0.0, 1.0 - sum(abs(float(x) - float(y)) for x, y in zip(a, b)) / 5.0)
        for a, b in zip(ca, cb)
    ) / len(ca)
    ha, hb = fp_a.get("palette_hist") or [], fp_b.get("palette_hist") or []
    if ha and hb and len(ha) == len(hb):
        pal = min(1.0, sum(math.sqrt(max(0.0, float(a)) * max(0.0, float(b))) for a, b in zip(ha, hb)))
        combined = 0.60 * spatial + 0.40 * pal
    else:
        combined = spatial
    return round(min(1.0, max(0.0, combined)), 6)
