"""Shape reading on a binary mask. Pure logic, standard library only.

Each 4-connected object becomes a shape with area, bounding box, centroid, fill, aspect and a class
(fixed rules), and real boundary geometry:
  corners        hull vertices whose heading turns by CORNER_DEG degrees or more
  hull_vertices  vertices of the simplified boundary
  curve_share    share of vertices turning less than CORNER_DEG (a curved boundary)
  straight_ratio share of the perimeter made of edges of at least MIN_EDGE px
  solidity       object area over its convex hull area
Boundary: convex hull, then Ramer-Douglas-Peucker simplification with RDP_EPS.
"""
from __future__ import annotations

import math
from collections import deque

MIN_AREA = 12
MAX_COMPONENTS = 250
CORNER_DEG = 50.0
RDP_EPS = 1.5
MIN_EDGE = 4.0


def components(mask):
    h = len(mask)
    w = len(mask[0]) if h else 0
    seen = [[False] * w for _ in range(h)]
    out = []
    for y in range(h):
        row = mask[y]
        srow = seen[y]
        for x in range(w):
            if row[x] and not srow[x]:
                q = deque([(y, x)])
                srow[x] = True
                pts = []
                while q:
                    cy, cx = q.popleft()
                    pts.append((cy, cx))
                    if cy > 0 and mask[cy - 1][cx] and not seen[cy - 1][cx]:
                        seen[cy - 1][cx] = True
                        q.append((cy - 1, cx))
                    if cy + 1 < h and mask[cy + 1][cx] and not seen[cy + 1][cx]:
                        seen[cy + 1][cx] = True
                        q.append((cy + 1, cx))
                    if cx > 0 and mask[cy][cx - 1] and not seen[cy][cx - 1]:
                        seen[cy][cx - 1] = True
                        q.append((cy, cx - 1))
                    if cx + 1 < w and mask[cy][cx + 1] and not seen[cy][cx + 1]:
                        seen[cy][cx + 1] = True
                        q.append((cy, cx + 1))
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


def _dist(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _perp(p, a, b):
    if a == b:
        return _dist(p, a)
    num = abs((b[0] - a[0]) * (a[1] - p[1]) - (a[0] - p[0]) * (b[1] - a[1]))
    return num / _dist(a, b)


def rdp(points, eps):
    if len(points) < 3:
        return list(points)
    start, end = points[0], points[-1]
    dmax, idx = 0.0, 0
    for i in range(1, len(points) - 1):
        d = _perp(points[i], start, end)
        if d > dmax:
            dmax, idx = d, i
    if dmax > eps:
        left = rdp(points[: idx + 1], eps)
        right = rdp(points[idx:], eps)
        return left[:-1] + right
    return [start, end]


def convex_hull(points):
    pts = sorted(set(points))
    if len(pts) <= 2:
        return pts

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    lower = []
    for p in pts:
        while len(lower) >= 2 and cross(lower[-2], lower[-1], p) <= 0:
            lower.pop()
        lower.append(p)
    upper = []
    for p in reversed(pts):
        while len(upper) >= 2 and cross(upper[-2], upper[-1], p) <= 0:
            upper.pop()
        upper.append(p)
    return lower[:-1] + upper[:-1]


def _turn(a, b, c):
    h1 = math.atan2(b[1] - a[1], b[0] - a[0])
    h2 = math.atan2(c[1] - b[1], c[0] - b[0])
    d = abs(math.degrees(h2 - h1)) % 360
    return 360 - d if d > 180 else d


def _poly_area(poly):
    s = 0.0
    for i in range(len(poly)):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % len(poly)]
        s += x1 * y2 - x2 * y1
    return abs(s) / 2


def geometry(xy):
    hull = convex_hull(xy)
    if len(hull) < 3:
        return {
            "corners": 0, "hull_vertices": len(hull), "curve_share": 0.0,
            "straight_ratio": 0.0, "solidity": 1.0, "perimeter": 0.0,
        }
    closed = hull + [hull[0]]
    per = sum(_dist(closed[i], closed[i + 1]) for i in range(len(closed) - 1))
    simp = rdp(closed, RDP_EPS)
    verts = simp[:-1] if len(simp) > 1 and simp[0] == simp[-1] else simp
    n = len(verts)
    turns = [_turn(verts[i - 1], verts[i], verts[(i + 1) % n]) for i in range(n)] if n >= 3 else []
    sharp = [t >= CORNER_DEG for t in turns]
    corner_flags = [sharp[i] and sharp[(i + 1) % n] for i in range(n)] if n >= 2 else sharp
    corners = sum(1 for f in corner_flags if f)
    curved = sum(1 for t, f in zip(turns, corner_flags) if 0 < t < CORNER_DEG and not f)
    edges = [_dist(verts[i], verts[(i + 1) % n]) for i in range(n)] if n >= 2 else []
    straight = sum(e for e in edges if e >= MIN_EDGE)
    harea = _poly_area(hull)
    return {
        "corners": corners,
        "hull_vertices": n,
        "curve_share": round(curved / n, 4) if n else 0.0,
        "straight_ratio": round(min(1.0, straight / per), 4) if per else 0.0,
        "solidity": round(min(1.0, len(xy) / harea), 4) if harea > 0 else 1.0,
        "perimeter": round(per, 3),
    }


def analyse(mask, min_area: int = MIN_AREA):
    valid = [pts for pts in components(mask) if len(pts) >= min_area]
    if len(valid) > MAX_COMPONENTS:
        valid.sort(key=len, reverse=True)
        valid = valid[:MAX_COMPONENTS]
    out = []
    for pts in valid:
        f = features(pts)
        f["class"] = classify(f)
        xy = [(x, y) for (y, x) in pts]
        f.update(geometry(xy))
        out.append(f)
    out.sort(key=lambda s: (s["centroid"][1], s["centroid"][0]))
    return out
