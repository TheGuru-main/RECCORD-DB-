"""Pixel grid: 8x8 colour and contrast fingerprint, 708-palette histogram, and GSP placement for images.

Tensor-tiled reduction over (8, 8, 64, 3) blocks + quantised palette lookup cache (32 levels per channel).
Placement uses the grid's start-row rule on the image's label.
"""
from __future__ import annotations

import math
from functools import lru_cache
from typing import Any

import numpy as np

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
    arr = np.asarray(rgb, dtype=np.uint8)
    block = WORK // FP_COLS

    # Vectorized WCAG luminance across all 4,096 pixels simultaneously
    norm_rgb = arr.astype(np.float64) / 255.0
    lin_rgb = np.where(norm_rgb <= 0.03928, norm_rgb / 12.92, ((norm_rgb + 0.055) / 1.055) ** 2.4)
    lum_map = 0.2126 * lin_rgb[..., 0] + 0.7152 * lin_rgb[..., 1] + 0.0722 * lin_rgb[..., 2]

    # Reshape into 8x8 warp tiles of 64 pixels each: (8, 8, 64, 3) and (8, 8, 64)
    tiles_rgb = arr.reshape(FP_ROWS, block, FP_COLS, block, 3).transpose(0, 2, 1, 3, 4).reshape(FP_ROWS, FP_COLS, -1, 3)
    tiles_lum = lum_map.reshape(FP_ROWS, block, FP_COLS, block).transpose(0, 2, 1, 3).reshape(FP_ROWS, FP_COLS, -1)

    mean_lums = tiles_lum.mean(axis=-1)
    rms_cs = np.sqrt(np.mean((tiles_lum - mean_lums[..., None]) ** 2, axis=-1))
    mean_rgb = tiles_rgb.mean(axis=2) / 255.0

    cells: list[list[float]] = []
    for gy in range(FP_ROWS):
        for gx in range(FP_COLS):
            cells.append([
                round(float(1.0 - mean_lums[gy, gx]), 5),
                round(float(min(1.0, rms_cs[gy, gx] * 2.0)), 5),
                round(float(mean_rgb[gy, gx, 0]), 5),
                round(float(mean_rgb[gy, gx, 1]), 5),
                round(float(mean_rgb[gy, gx, 2]), 5),
            ])

    # Palette histogram via quantised key grouping
    q_arr = (arr.reshape(-1, 3) >> 3).astype(np.int32)
    q_keys = (q_arr[:, 0] << 10) | (q_arr[:, 1] << 5) | q_arr[:, 2]
    uniq_keys, uniq_counts = np.unique(q_keys, return_counts=True)
    hist = [0.0] * _PALETTE_LEN
    for k, cnt in zip(uniq_keys.tolist(), uniq_counts.tolist()):
        idx = _nearest_quantised(((k >> 10) & 31, (k >> 5) & 31, k & 31))
        hist[idx] += float(cnt)

    total = float(WORK * WORK) or 1.0
    norm_hist = [round(v / total, 6) for v in hist]
    dominant = max(range(_PALETTE_LEN), key=lambda i: hist[i])

    from app.core.ruid_formulas import contrast_metrics
    cm = contrast_metrics(lum_map.ravel().tolist())

    return {
        "rows": FP_ROWS,
        "cols": FP_COLS,
        "cells": cells,
        "palette_hist": norm_hist,
        "dominant_palette": dominant,
        "dominant_hex": _PALETTE[dominant]["hex"],
        "contrast": {"michelson": round(cm["michelson"], 5), "rms": round(cm["rms"], 5)},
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
