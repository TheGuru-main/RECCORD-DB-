"""Pixel-count curvature of an object mask. Vectorized tensor sliding-window kernel.

A 5x5 window is scanned over every boundary pixel of the object mask, and the object pixels inside it are
counted via contiguous 2D tensor shifting. A straight edge fills about half the window, so its curvature is
near 0. A corner or a tight curve moves the count away from half, so its curvature rises toward 1.
  curvature_pixel = 2 * |n / 25 - 0.5|, where n is the object pixel count in the window.
"""
from __future__ import annotations

import numpy as np

WINDOW = 5


def object_mask(rgb, side: int = 400):
    """Binary object mask of an RGB image, shrunk to at most side x side. Returns (mask, width, height)."""
    small = rgb.convert("L")
    small.thumbnail((side, side))
    w, h = small.size
    arr = np.asarray(small, dtype=np.uint8)
    dark = float(arr.mean()) > 127.0
    binary = (arr < 128) if dark else (arr > 127)
    return binary.tolist(), w, h


def pixel_curvature(mask, window: int = WINDOW) -> dict:
    h = len(mask)
    w = len(mask[0]) if h else 0
    if h == 0 or w == 0:
        return {"mean": 0.0, "boundary_pixels": 0}

    m = np.asarray(mask, dtype=np.int32)
    r = window // 2
    total = float(window * window)

    # 4-connected interior check across the entire tensor at once
    p1 = np.pad(m, 1, mode="constant", constant_values=0)
    interior = (
        (m == 1)
        & (p1[:-2, 1:-1] == 1)
        & (p1[2:, 1:-1] == 1)
        & (p1[1:-1, :-2] == 1)
        & (p1[1:-1, 2:] == 1)
    )
    boundary = (m == 1) & (~interior)
    count = int(boundary.sum())
    if count == 0:
        return {"mean": 0.0, "boundary_pixels": 0}

    # 2D sliding-window tensor accumulation (5x5 kernel)
    pr = np.pad(m, r, mode="constant", constant_values=0)
    win_sum = np.zeros((h, w), dtype=np.int32)
    for dy in range(window):
        for dx in range(window):
            win_sum += pr[dy : dy + h, dx : dx + w]

    curv_vals = 2.0 * np.abs((win_sum[boundary].astype(np.float64) / total) - 0.5)
    mean = float(curv_vals.mean())
    return {"mean": round(min(1.0, mean), 6), "boundary_pixels": count}
