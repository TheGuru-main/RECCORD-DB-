"""RUID formulas for OCR readings and jobs.

Additions that run alongside the four-axis identifier and GSP placement; nothing is replaced.
F1 spatial lattice, F2 lexical-spectral, F3 geometric contour, F4 chromatic-biometric (pixel curvature).
H1 linear position, H2 replica harmonic, H3 crawl decay, H4 binding.
Row: placement's definition, L = characters of the normalised label, S = sum of its alphabet chain.
chain_row: the same start-row rule on the alphabet token count, reported as a separate reading.
"""
from __future__ import annotations

import math
from collections import Counter

from app.core.boards import letter_chain
from app.core.crawler import K_BACK, K_FORWARD
from app.core.gsp import normalize_label
from app.core.grid4d import start_row
from app.core.ruid_artifacts import luminance, palette

GRID_ROWS = 64
GRID_COLS = 1331
TOTAL_CELLS = GRID_ROWS * GRID_COLS
REPLICAS = 5
RACK_D = 3
TEXT_SPAN = GRID_COLS
DFT_CAP = 512
PAL_MAX = len(palette()) - 1

PROFILES = {
    "scrape": (0.20, 0.45, 0.20, 0.15),
    "receipt": (0.15, 0.55, 0.25, 0.05),
    "scan_doc": (0.15, 0.45, 0.30, 0.10),
    "biometric": (0.15, 0.05, 0.30, 0.50),
    "seal": (0.20, 0.10, 0.40, 0.30),
}


def _clamp(v) -> float:
    return min(1.0, max(0.0, float(v)))


def cell_index_0(row_1: int, col_0: int) -> int:
    return (row_1 - 1) * GRID_COLS + col_0


def split_cell(start_row_1: int, c0: int, k: int) -> tuple:
    return ((start_row_1 - 1 + RACK_D * k) % GRID_ROWS) + 1, (c0 + k) % GRID_COLS


def placement_rows(label: str, language: str = "en") -> dict:
    norm = normalize_label((label or "image")[:80])
    chain = letter_chain(norm, language) or [0]
    return {
        "label": norm,
        "row": start_row(len(norm), sum(chain)),
        "col": chain[0] % GRID_COLS,
        "chain_row": start_row(len(chain), sum(chain)),
        "chain": chain,
    }


# ---- GSP helpers (H1-H4) ----

def h1_linear_position(row_1: int, col_0: int) -> float:
    return round(_clamp((cell_index_0(row_1, col_0) + 1) / TOTAL_CELLS), 9)


def h2_replica_harmonic(start_row_1: int, c0: int) -> float:
    acc = 0.0
    for k in range(REPLICAS):
        rk, ck = split_cell(start_row_1, c0, k)
        acc += (rk / GRID_ROWS) * ((ck + 1) / GRID_COLS)
    return round(acc / REPLICAS, 9)


def h3_crawl_decay(entry_cell_0: int, target_cell_0: int, back_offset: int = 0) -> float:
    delta = (target_cell_0 - entry_cell_0) % K_FORWARD
    f_term = 1.0 - delta / max(K_FORWARD - 1, 1)
    b_term = 1.0 - min(max(back_offset, 0), K_BACK) / (K_BACK + 1)
    return round(f_term * b_term, 6)


def h4_binding(row_1: int, col_0: int, axes: dict, weights: dict, palette_idx: int = 0) -> float:
    total_w = sum(weights.values()) or 1.0
    geom = sum(axes.get(k, 0.0) * weights.get(k, 0.0) for k in weights) / total_w
    pal = min(max(palette_idx, 0), PAL_MAX) / PAL_MAX
    return round(_clamp(0.25 * h1_linear_position(row_1, col_0) + 0.15 * h2_replica_harmonic(row_1, col_0)
                        + 0.45 * geom + 0.15 * pal), 6)


# ---- Scrapers (F1-F4) ----

def f1_spatial_lattice(r0: int, c0: int) -> float:
    vals = [(cell_index_0(*split_cell(r0, c0, k)) + 1) / TOTAL_CELLS for k in range(REPLICAS)]
    return _clamp(sum(vals) / REPLICAS)


def f2_mean_index(chain, span: int = TEXT_SPAN) -> float:
    """Owner of the mean alphabet index: mean(chain) / span. Read by F2 and by the identifier's text axis."""
    if not chain:
        return 0.0
    return _clamp((sum(chain) / len(chain)) / span)


def f2_lexical_spectral(text: str, language: str = "en", line_confidences=None) -> tuple:
    chain = (letter_chain(text, language) or [])[:DFT_CAP] if text else []
    n = len(chain)
    if n == 0:
        return 0.0, chain
    mean = sum(chain) / n
    counts = Counter(chain)
    entropy = -sum((c / n) * math.log2(c / n) for c in counts.values())
    re1 = sum(chain[t] * math.cos(2 * math.pi * t / n) for t in range(n))
    im1 = sum(chain[t] * math.sin(2 * math.pi * t / n) for t in range(n))
    e1 = math.hypot(re1, im1)
    qbar = (sum(line_confidences) / len(line_confidences)) if line_confidences else 1.0
    raw = 0.45 * (mean / TEXT_SPAN) + 0.35 * (entropy / math.log2(TEXT_SPAN)) + 0.20 * min(1.0, e1 / TEXT_SPAN)
    return _clamp(qbar * raw), chain


def f3_geometric_contour(shapes) -> float:
    if not shapes:
        return 0.0
    total = 0.0
    for s in shapes:
        total += (0.30 * _clamp(s.get("fill", 0.0)) + 0.30 * _clamp(s.get("straight_ratio", 0.0))
                  + 0.20 * _clamp(s.get("solidity", 1.0)) + 0.20 * _clamp(1.0 - s.get("curve_share", 0.0)))
    return _clamp(total / len(shapes))


def f4_chromatic_biometric(fp, curvature: float = 0.0) -> float:
    """0.40 * mean cell weight + 0.35 * pixel curvature + 0.25 * (1 - spread of channel means)."""
    cells = (fp or {}).get("cells") or []
    if not cells:
        return 0.0
    n = len(cells)
    w_bar = sum(c[0] for c in cells) / n
    means = [sum(c[i] for c in cells) / n for i in (2, 3, 4)]
    mu = sum(means) / 3
    sigma = math.sqrt(sum((m - mu) ** 2 for m in means) / 3)
    return _clamp(0.40 * w_bar + 0.35 * _clamp(curvature) + 0.25 * (1.0 - sigma))


def ruid_read(*, label: str, text: str = "", language: str = "en", shapes=None, fingerprint=None,
              line_confidences=None, job: str = "scrape", curvature: float = 0.0) -> dict:
    profile = job if job in PROFILES else "scrape"
    w1, w2, w3, w4 = PROFILES[profile]
    place = placement_rows(label, language)
    f1 = f1_spatial_lattice(place["row"], place["col"])
    f2, _ = f2_lexical_spectral(text or "", language, line_confidences)
    f3 = f3_geometric_contour(shapes or [])
    f4 = f4_chromatic_biometric(fingerprint, curvature)
    composite = _clamp(w1 * f1 + w2 * f2 + w3 * f3 + w4 * f4)
    axes = {"F1": f1, "F2": f2, "F3": f3, "F4": f4}
    weights = {"F1": w1, "F2": w2, "F3": w3, "F4": w4}
    dom = int((fingerprint or {}).get("dominant_palette", 0))
    return {
        "scraper": "RUID",
        "job": profile,
        "formulas": {"F1_spatial_lattice": round(f1, 6), "F2_lexical_spectral": round(f2, 6),
                     "F3_geometric_contour": round(f3, 6), "F4_chromatic_biometric": round(f4, 6)},
        "weights": weights,
        "composite_score": round(composite, 6),
        "helpers": {
            "H1_linear_position": h1_linear_position(place["row"], place["col"]),
            "H2_replica_harmonic": h2_replica_harmonic(place["row"], place["col"]),
            "H4_binding": h4_binding(place["row"], place["col"], axes, weights, dom),
            "row": place["row"],
            "col": place["col"],
            "chain_row": place["chain_row"],
        },
        "curvature": round(_clamp(curvature), 6),
        "stored": False,
    }


def ruid_compare(a: dict, b: dict) -> float:
    fa, fb = a.get("formulas") or {}, b.get("formulas") or {}
    wa = a.get("weights") or {}
    pairs = (("F1", "F1_spatial_lattice"), ("F2", "F2_lexical_spectral"),
             ("F3", "F3_geometric_contour"), ("F4", "F4_chromatic_biometric"))
    acc, total = 0.0, 0.0
    for wk, fk in pairs:
        w = float(wa.get(wk, 0.0))
        if w > 0:
            acc += w * (1.0 - abs(float(fa.get(fk, 0.0)) - float(fb.get(fk, 0.0))))
            total += w
    return round(_clamp(acc / total), 6) if total else 0.0


# ---- Metrics ----

def wcag_contrast(rgb1, rgb2) -> float:
    y1, y2 = luminance(rgb1), luminance(rgb2)
    return round((max(y1, y2) + 0.05) / (min(y1, y2) + 0.05), 3)


def contrast_metrics(lums) -> dict:
    """Owner of Michelson and RMS contrast. pixel_grid and cell_grid read this; nothing else computes them."""
    return michelson_rms(lums)


def michelson_rms(lums) -> dict:
    if not lums:
        return {"michelson": 0.0, "rms": 0.0}
    lo, hi = min(lums), max(lums)
    mean = sum(lums) / len(lums)
    return {
        "michelson": round((hi - lo) / (hi + lo), 5) if (hi + lo) > 0 else 0.0,
        "rms": round(math.sqrt(sum((v - mean) ** 2 for v in lums) / len(lums)), 5),
    }


def rg_chromaticity(rgb) -> list:
    r, g, b = int(rgb[0]), int(rgb[1]), int(rgb[2])
    s = (r + g + b) or 1
    return [round(r / s, 5), round(g / s, 5), round(b / s, 5)]


def redmean_distance(c1, c2) -> float:
    rmean = 0.5 * (c1[0] + c2[0])
    dr, dg, db = c1[0] - c2[0], c1[1] - c2[1], c1[2] - c2[2]
    return math.sqrt((2 + rmean / 256) * dr * dr + 4 * dg * dg + (2 + (255 - rmean) / 256) * db * db)


def object_height(bbox, image_height: int, distance_m=None, focal_px=None, ref_real=None, ref_px=None) -> dict:
    px_h = max(1, int(bbox[3]) - int(bbox[1]) + 1)
    img_h = max(1, int(image_height))
    real = None
    if distance_m is not None and focal_px:
        real = round(px_h * distance_m / focal_px, 4)
    elif ref_real is not None and ref_px:
        real = round(ref_real * px_h / ref_px, 4)
    return {"image_height_px": img_h, "object_height_px": px_h,
            "height_ratio": round(px_h / img_h, 6), "real_height": real}


def linear_expansion(length_0: float, alpha: float, delta_t: float) -> dict:
    dl = length_0 * alpha * delta_t
    return {"delta_length": round(dl, 8), "expanded_length": round(length_0 + dl, 8)}


def menger_curvature(p1, p2, p3) -> float:
    a = math.hypot(p2[0] - p1[0], p2[1] - p1[1])
    b = math.hypot(p3[0] - p2[0], p3[1] - p2[1])
    c = math.hypot(p1[0] - p3[0], p1[1] - p3[1])
    denom = a * b * c
    if denom == 0:
        return 0.0
    area2 = abs((p2[0] - p1[0]) * (p3[1] - p1[1]) - (p2[1] - p1[1]) * (p3[0] - p1[0]))
    return round(2.0 * area2 / denom, 6)


def bearing(p1, p2) -> dict:
    dx, dy = p2[0] - p1[0], p2[1] - p1[1]
    deg = math.degrees(math.atan2(dx, -dy)) % 360.0
    names = ("north", "north_east", "east", "south_east", "south", "south_west", "west", "north_west")
    return {"bearing_deg": round(deg, 2), "compass": names[int((deg + 22.5) // 45) % 8]}


def principal_axis(points) -> dict:
    n = len(points)
    if n == 0:
        return {"angle_deg": 0.0}
    mx = sum(p[0] for p in points) / n
    my = sum(p[1] for p in points) / n
    u20 = sum((p[0] - mx) ** 2 for p in points)
    u02 = sum((p[1] - my) ** 2 for p in points)
    u11 = sum((p[0] - mx) * (p[1] - my) for p in points)
    return {"angle_deg": round(math.degrees(0.5 * math.atan2(2.0 * u11, u20 - u02)), 2)}
