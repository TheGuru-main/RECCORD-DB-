"""Shape reader check. Standard library only: runs in Termux with python3.

Run from the repo root: python3 backend/tests/shape_reader_check.py
Thresholds and geometry are tested on synthetic shapes.
"""

import importlib.util
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("shape_reader", ROOT / "backend/app/core/shape_reader.py")
sr = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sr)


def blank(h, w):
    return [[False] * w for _ in range(h)]


def disk(r=8, size=30):
    m = blank(size, size)
    for y in range(size):
        for x in range(size):
            if (x - 15) ** 2 + (y - 15) ** 2 <= r * r:
                m[y][x] = True
    return m


def rect(y0, x0, h, w, size=40):
    m = blank(size, size)
    for y in range(y0, y0 + h):
        for x in range(x0, x0 + w):
            m[y][x] = True
    return m


def triangle(size=30):
    m = blank(size, size)
    for y in range(20):
        for x in range(y + 1):
            m[y][x] = True
    return m


def merge(a, b):
    return [[a[y][x] or b[y][x] for x in range(len(a[0]))] for y in range(len(a))]


c_disk = sr.analyse(disk())
c_sq = sr.analyse(rect(5, 5, 10, 10))
c_rect = sr.analyse(rect(2, 2, 8, 20))
c_line = sr.analyse(rect(10, 2, 1, 30))
c_tri = sr.analyse(triangle())
two = sr.analyse(merge(rect(2, 2, 10, 10), rect(20, 20, 10, 10)))

checks = {
    "disk is one shape": len(c_disk) == 1,
    "disk is a circle": bool(c_disk) and c_disk[0]["class"] == "circle",
    "square is a square": bool(c_sq) and c_sq[0]["class"] == "square",
    "rectangle is a rectangle": bool(c_rect) and c_rect[0]["class"] == "rectangle",
    "line is a line": bool(c_line) and c_line[0]["class"] == "line",
    "triangle is a triangle": bool(c_tri) and c_tri[0]["class"] == "triangle",
    "two separate squares are two shapes": len(two) == 2,
    "small specks are ignored": sr.analyse(rect(0, 0, 2, 2)) == [],
    "square has four corners": bool(c_sq) and c_sq[0]["corners"] == 4,
    "rectangle has four corners": bool(c_rect) and c_rect[0]["corners"] == 4,
    "triangle has three corners": bool(c_tri) and c_tri[0]["corners"] == 3,
    "disk has a curved boundary": bool(c_disk) and c_disk[0]["curve_share"] > 0.5,
    "disk has no corners": bool(c_disk) and c_disk[0]["corners"] == 0,
    "square edges are straight": bool(c_sq) and c_sq[0]["straight_ratio"] > 0.9,
    "solidity is between 0 and 1": bool(c_disk) and 0 < c_disk[0]["solidity"] <= 1,
    "bounding box is inside the mask": all(0 <= s["bbox"][0] <= s["bbox"][2] < 40 for s in c_sq),
    "analysis is deterministic": sr.analyse(disk()) == sr.analyse(disk()),
}
for k, v in checks.items():
    print("PASS" if v else "FAIL", k)
print("ALL PASS" if all(checks.values()) else "SOME FAIL")
sys.exit(0 if all(checks.values()) else 1)
