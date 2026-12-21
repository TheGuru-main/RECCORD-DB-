"""Reading grid for one image: a letterboxed 64 x 1331 grid of cells, one reading pixel per cell.

A helper for image and PDF reading. It does not place anything on the commit grid, and nothing is stored:
each call recomputes from the image. The image keeps its aspect ratio (letterboxed onto background
equal to its median colour), so the cells carry true geometry. Rows are processed in parallel chunks.

Per cell: weight (1 - luminance), contrast (local 3x3 standard deviation), nearest palette index,
boundary curvature (5x5 pixel-count window, object cells only), directional derivatives, and F5 energy/entropy.
"""
from __future__ import annotations

import os
from concurrent.futures import ThreadPoolExecutor

import numpy as np
from PIL import Image

ROWS = 64
COLS = 1331
MAX_WINDOW = 4096
CHUNK_ROWS = 2

def letterbox(img):
    rgb = img.convert("RGB")
    w, h = rgb.size
    scale = min(COLS / w, ROWS / h)
    nw = max(1, min(COLS, round(w * scale)))
    nh = max(1, min(ROWS, round(h * scale)))
    small = rgb.resize((nw, nh), Image.LANCZOS)
    pad = tuple(int(v) for v in np.median(np.asarray(small).reshape(-1, 3), axis=0))
    canvas = Image.new("RGB", (COLS, ROWS), pad)
    ox, oy = (COLS - nw) // 2, (ROWS - nh) // 2
    canvas.paste(small, (ox, oy))
    meta = {
        "source_size": [w, h],
        "fit_size": [nw, nh],
        "offset": [ox, oy],
        "scale": round(scale, 6),
        "pad_rgb": list(pad),
    }
    return np.asarray(canvas, dtype=np.float32), meta

def _palette_index(rgb):
    from app.core.pixel_grid import _PALETTE_RGB
    pal = np.array(_PALETTE_RGB, dtype=np.float32)
    out = np.empty((ROWS, COLS), dtype=np.int32)

    def work(r0, r1):
        block = rgb[r0:r1].reshape(-1, 3)
        r = block[:, 0:1]
        g = block[:, 1:2]
        b = block[:, 2:3]
        pr, pg, pb = pal[:, 0][None, :], pal[:, 1][None, :], pal[:, 2][None, :]
        rmean = (r + pr) / 2.0
        dr, dg, db = r - pr, g - pg, b - pb
        d = (2.0 + rmean / 256.0) * dr * dr + 4.0 * dg * dg + (2.0 + (255.0 - rmean) / 256.0) * db * db
        out[r0:r1] = np.argmin(d, axis=1).reshape(r1 - r0, COLS)

    chunks = [(i, min(i + CHUNK_ROWS, ROWS)) for i in range(0, ROWS, CHUNK_ROWS)]
    with ThreadPoolExecutor(max_workers=min(4, os.cpu_count() or 1)) as ex:
        list(ex.map(lambda c: work(*c), chunks))
    return out

def _local_std(x):
    p = np.pad(x, 1, mode="edge")
    s = np.zeros_like(x)
    sq = np.zeros_like(x)
    for dy in range(3):
        for dx in range(3):
            v = p[dy:dy + ROWS, dx:dx + COLS]
            s += v
            sq += v * v
    m = s / 9.0
    return np.sqrt(np.maximum(sq / 9.0 - m * m, 0.0)) / 255.0

def _curvature(mask):
    m = mask.astype(np.int32)
    p2 = np.pad(m, 2, mode="constant")
    n = np.zeros_like(m)
    for dy in range(-2, 3):
        for dx in range(-2, 3):
            n += p2[2 + dy:2 + dy + ROWS, 2 + dx:2 + dx + COLS]
    p1 = np.pad(m, 1, mode="constant")
    interior = (
        (m == 1)
        & (p1[:-2, 1:-1] == 1)
        & (p1[2:, 1:-1] == 1)
        & (p1[1:-1, :-2] == 1)
        & (p1[1:-1, 2:] == 1)
    )
    boundary = (m == 1) & ~interior
    curv = np.where(boundary, 2.0 * np.abs(n / 25.0 - 0.5), 0.0).astype(np.float32)
    return curv, boundary

def gradient_entropy_metrics(weight: np.ndarray) -> dict:
    """F5 helper: vectorized row/col partial derivatives and Shannon entropy over the 64 x 1331 grid."""
    from app.core.ruid_formulas import f5_grid_gradient_entropy, grid_partial_derivatives

    deriv = grid_partial_derivatives(weight)
    f5 = f5_grid_gradient_entropy(weight)
    return {
        "f5_score": f5,
        "mean_grad_mag": deriv["mean_grad_mag"],
        "mean_laplacian": deriv["mean_laplacian"],
        "row_energy": deriv["row_energy"],
        "col_energy": deriv["col_energy"],
    }

def compute(img) -> dict:
    rgb, meta = letterbox(img)
    lum = 0.299 * rgb[:, :, 0] + 0.587 * rgb[:, :, 1] + 0.114 * rgb[:, :, 2]
    dark_objects = lum.mean() > 127
    mask = (lum < 128) if dark_objects else (lum > 127)
    weight = 1.0 - lum / 255.0
    contrast = _local_std(lum)
    pidx = _palette_index(rgb)
    curv, boundary = _curvature(mask)
    return {
        "rgb": rgb,
        "mask": mask,
        "weight": weight,
        "contrast": contrast,
        "palette": pidx,
        "curvature": curv,
        "boundary": boundary,
        "meta": meta,
    }

def summary(img, precomputed: dict | None = None) -> dict:
    from app.core.pixel_grid import _PALETTE
    a = precomputed if precomputed is not None else compute(img)
    mask = a["mask"]
    boundary = a["boundary"]
    counts = np.bincount(a["palette"].ravel(), minlength=len(_PALETTE))
    order = np.argsort(counts)[::-1][:5]
    total = float(ROWS * COLS)
    rows_any = np.where(mask.any(axis=1))[0]
    cols_any = np.where(mask.any(axis=0))[0]
    bbox = None
    if rows_any.size and cols_any.size:
        bbox = {
            "row0": int(rows_any[0]),
            "row1": int(rows_any[-1]) + 1,
            "col0": int(cols_any[0]),
            "col1": int(cols_any[-1]) + 1,
        }
    dominant = int(order[0])
    f5_metrics = gradient_entropy_metrics(a["weight"])
    return {
        "grid": {"rows": ROWS, "cols": COLS, "cells": ROWS * COLS},
        "letterbox": a["meta"],
        "object_coverage": round(float(mask.mean()), 6),
        "object_bbox": bbox,
        "mean_weight": round(float(a["weight"].mean()), 6),
        "mean_contrast": round(float(a["contrast"].mean()), 6),
        "boundary_cells": int(boundary.sum()),
        "curvature_mean": round(float(a["curvature"][boundary].mean()), 6) if boundary.any() else 0.0,
        "dominant_palette": dominant,
        "top_palette": [{"index": int(i), "share": round(float(counts[i]) / total, 6)} for i in order],
        "f5_gradient_entropy": f5_metrics,
        "computed": True,
    }

def window(img, row0: int, row1: int, col0: int, col1: int, max_cells: int = MAX_WINDOW) -> dict:
    if not (0 <= row0 < row1 <= ROWS and 0 <= col0 < col1 <= COLS):
        raise ValueError("Window is outside the 64 x 1331 grid")
    area = (row1 - row0) * (col1 - col0)
    if area > max_cells:
        raise ValueError(f"Window holds {area} cells; the limit is {max_cells}. Ask for a smaller window.")
    a = compute(img)
    cells = []
    for r in range(row0, row1):
        for c in range(col0, col1):
            cells.append([
                r, c,
                round(float(a["weight"][r, c]), 5),
                round(float(a["contrast"][r, c]), 5),
                int(a["palette"][r, c]),
                round(float(a["curvature"][r, c]), 5),
                1 if a["mask"][r, c] else 0,
            ])
    return {
        "row0": row0, "row1": row1, "col0": col0, "col1": col1,
        "fields": ["row", "col", "weight", "contrast", "palette", "curvature", "object"],
        "cells": cells,
    }
