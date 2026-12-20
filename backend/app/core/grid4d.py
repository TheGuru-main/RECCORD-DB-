"""Four-axis identifier with extension axes from real geometry. Deterministic, no learned model. Pure logic.

Core axes, each in [0, 1]:
  position  GSP start row and column of the object's name. The helper expression
            (StartRow/1331)(col/1331)(1331/1331)(64/1331)/64 equals StartRow*col/(64*1331**2) * 1/1331 * 1331...
            rescaled here as row*col/(64*1331), so it lies in [0, 1].
  text      mean alphabet index of the text chain, over the index span.
  shape     mean fill of the detected shapes.
  colour    mean of the 8 by 8 fingerprint (weight, contrast, red, green, blue).
Extension axes from geometry:
  angles    corner vertices as a share of all boundary vertices.
  lines     mean straight-edge ratio of the shapes.
  curves    mean curved-boundary share of the shapes.
Returned to the caller only. Never stored on an object or on the grid.
"""

from __future__ import annotations

import math

GRID_ROWS = 64
GRID_COLS = 1331
REPLICAS = 5
TEXT_SPAN = 1331
AXES = ("position", "text", "shape", "colour", "angles", "lines", "curves")

JOB_WEIGHTS = {
    "scrape": {"position": 0.20, "text": 0.40, "shape": 0.15, "colour": 0.15, "angles": 0.05, "lines": 0.03, "curves": 0.02},
    "test": {"position": 0.20, "text": 0.40, "shape": 0.15, "colour": 0.15, "angles": 0.05, "lines": 0.03, "curves": 0.02},
    "shape": {"position": 0.10, "text": 0.10, "shape": 0.40, "colour": 0.05, "angles": 0.15, "lines": 0.10, "curves": 0.10},
    "pixel": {"position": 0.20, "text": 0.05, "shape": 0.05, "colour": 0.60, "angles": 0.05, "lines": 0.03, "curves": 0.02},
}


def _clamp(v: float) -> float:
    return min(1.0, max(0.0, v))


def start_row(length: int, total: int) -> int:
    """GSP start row: ((L + S - 1) mod 64) + 1."""
    return ((length + total - 1) % GRID_ROWS) + 1


def sample_helper(row: int, column: int) -> float:
    return (row / 1331) * (column / 1331) * (1331 / 1331) * (64 / 1331) / 64


def position_axis(row: int, column: int) -> float:
    return _clamp(((row - 1) * GRID_COLS + column + 1) / (GRID_ROWS * GRID_COLS))


def text_axis(chain, span: int = TEXT_SPAN) -> float:
    if not chain:
        return 0.0
    return _clamp((sum(chain) / len(chain)) / span)


def shape_axis(shapes) -> float:
    fills = [s.get("fill", 0.0) for s in shapes]
    return sum(fills) / len(fills) if fills else 0.0


def colour_axis(fp) -> float:
    if not fp or not fp.get("cells"):
        return 0.0
    cells = fp["cells"]
    return sum(sum(c) for c in cells) / (5 * len(cells))


def angles_axis(shapes) -> float:
    corners = sum(s.get("corners", 0) for s in shapes)
    verts = sum(s.get("hull_vertices", 0) for s in shapes)
    return _clamp(corners / verts) if verts else 0.0


def lines_axis(shapes) -> float:
    vals = [s.get("straight_ratio", 0.0) for s in shapes]
    return sum(vals) / len(vals) if vals else 0.0


def curves_axis(shapes) -> float:
    vals = [s.get("curve_share", 0.0) for s in shapes]
    return sum(vals) / len(vals) if vals else 0.0


def identify(job: str, name_chain, text_chain, shapes, fingerprint, span: int = TEXT_SPAN,
             label_len: int | None = None) -> dict:
    weights = dict(JOB_WEIGHTS.get(job, JOB_WEIGHTS["scrape"]))
    name_chain = list(name_chain or [0])
    chain_row = start_row(len(name_chain), sum(name_chain))
    row = start_row(label_len if label_len is not None else len(name_chain), sum(name_chain))
    column = name_chain[0] % GRID_COLS
    shapes = shapes or []
    axes = {
        "position": round(position_axis(row, column), 9),
        "text": round(text_axis(text_chain or [], span), 6),
        "shape": round(shape_axis(shapes), 6),
        "colour": round(colour_axis(fingerprint), 6),
        "angles": round(angles_axis(shapes), 6),
        "lines": round(lines_axis(shapes), 6),
        "curves": round(curves_axis(shapes), 6),
    }
    return {
        "job": job,
        "row": row,
        "chain_row": chain_row,
        "column": column,
        "axes": axes,
        "weights": weights,
        "vector": [axes[k] for k in AXES],
        "sample": round(sample_helper(row, column), 15),
        "stored": False,
    }


def similarity(a: dict, b: dict) -> float:
    acc, total = 0.0, 0.0
    for k in AXES:
        w = a["weights"].get(k, 0.0)
        if w <= 0:
            continue
        acc += w * (1 - abs(a["axes"][k] - b["axes"][k]))
        total += w
    return round(acc / total, 6) if total else 0.0


def detections(shapes, fingerprint, line_count: int) -> dict:
    counts: dict = {}
    for s in shapes or []:
        counts[s["class"]] = counts.get(s["class"], 0) + 1
    images = []
    if fingerprint and fingerprint.get("cells"):
        cells = fingerprint["cells"]
        n = len(cells)
        images.append({
            "kind": "picture",
            "mean_weight": round(sum(c[0] for c in cells) / n, 4),
            "mean_contrast": round(sum(c[1] for c in cells) / n, 4),
            "mean_colour": [round(sum(c[i] for c in cells) / n, 4) for i in (2, 3, 4)],
        })
    return {"images": images, "texts": {"lines": line_count}, "shapes": counts}


def spectral_profile(chain, bins: int = 8) -> list:
    n = len(chain)
    if n == 0:
        return [0.0] * bins
    out = []
    for m in range(bins):
        re_ = sum(chain[t] * math.cos(2 * math.pi * m * t / n) for t in range(n))
        im_ = sum(chain[t] * math.sin(2 * math.pi * m * t / n) for t in range(n))
        out.append(round(math.hypot(re_, im_) / n, 6))
    return out
