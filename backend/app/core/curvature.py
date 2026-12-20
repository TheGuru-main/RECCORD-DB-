"""Pixel-count curvature of an object mask. Pure logic.

A 5x5 window is scanned over every boundary pixel of the object mask, and the object pixels inside it are
counted inline. A straight edge fills about half the window, so its curvature is near 0. A corner or a tight
curve moves the count away from half, so its curvature rises toward 1.
  curvature_pixel = 2 * |n / 25 - 0.5|, where n is the object pixel count in the window.
"""
from __future__ import annotations

WINDOW = 5


def object_mask(rgb, side: int = 400):
    """Binary object mask of an RGB image, shrunk to at most side x side. Returns (mask, width, height)."""
    small = rgb.convert("L")
    small.thumbnail((side, side))
    w, h = small.size
    px = list(small.getdata())
    dark = sum(px) / len(px) > 127
    flat = [(v < 128) if dark else (v > 127) for v in px]
    mask = [flat[y * w:(y + 1) * w] for y in range(h)]
    return mask, w, h


def pixel_curvature(mask, window: int = WINDOW) -> dict:
    h = len(mask)
    w = len(mask[0]) if h else 0
    r = window // 2
    total = float(window * window)
    acc = 0.0
    count = 0
    for y in range(h):
        row = mask[y]
        for x in range(w):
            if not row[x]:
                continue
            on_edge = (y > 0 and y < h - 1 and x > 0 and x < w - 1
                       and mask[y - 1][x] and mask[y + 1][x] and row[x - 1] and row[x + 1])
            if on_edge:
                continue
            n = 0
            for dy in range(-r, r + 1):
                yy = y + dy
                if yy < 0 or yy >= h:
                    continue
                mr = mask[yy]
                for dx in range(-r, r + 1):
                    xx = x + dx
                    if 0 <= xx < w and mr[xx]:
                        n += 1
            acc += 2.0 * abs(n / total - 0.5)
            count += 1
    mean = (acc / count) if count else 0.0
    return {"mean": round(min(1.0, mean), 6), "boundary_pixels": count}
