"""Shape reading on a binary mask. Pure logic, no learned model, no embedding.

A mask is a list of rows of booleans (True = object pixel). Each 4-connected component becomes a shape
with features (area, bounding box, centroid, fill, aspect) and a class. Classes are fixed rules.
Thresholds are tuned on synthetic shapes only. Human detection is not here.
"""

from __future__ import annotations

from collections import deque

MIN_AREA = 12


def components(mask):
    h = len(mask)
    w = len(mask[0]) if h else 0
    seen = [[False] * w for _ in range(h)]
    out = []
    for y in range(h):
        for x in range(w):
            if mask[y][x] and not seen[y][x]:
                q = deque([(y, x)])
                seen[y][x] = True
                pts = []
                while q:
                    cy, cx = q.popleft()
                    pts.append((cy, cx))
                    for ny, nx in ((cy - 1, cx), (cy + 1, cx), (cy, cx - 1), (cy, cx + 1)):
                        if 0 <= ny < h and 0 <= nx < w and mask[ny][nx] and not seen[ny][nx]:
                            seen[ny][nx] = True
                            q.append((ny, nx))
                out.append(pts)
    return out


def features(pts):
    ys = [p[0] for p in pts]
    xs = [p[1] for p in pts]
    y0, y1, x0, x1 = min(ys), max(ys), min(xs), max(xs)
    bw = x1 - x0 + 1
    bh = y1 - y0 + 1
    area = len(pts)
    return {
        "area": area,
        "bbox": [x0, y0, x1, y1],
        "centroid": [round(sum(xs) / area, 3), round(sum(ys) / area, 3)],
        "fill": round(area / (bw * bh), 4),
        "aspect": round(bw / bh, 4),
    }


def classify(f):
    a, fill = f["aspect"], f["fill"]
    if a > 5 or a < 0.2:
        return "line"
    if 0.6 <= fill <= 0.84 and 0.85 <= a <= 1.15:
        return "circle"
    if fill >= 0.9 and 0.85 <= a <= 1.15:
        return "square"
    if fill >= 0.9:
        return "rectangle"
    if 0.4 <= fill <= 0.55:
        return "triangle"
    return "shape"


def analyse(mask, min_area: int = MIN_AREA):
    out = []
    for pts in components(mask):
        if len(pts) < min_area:
            continue
        f = features(pts)
        f["class"] = classify(f)
        out.append(f)
    out.sort(key=lambda s: (s["centroid"][1], s["centroid"][0]))
    return out
