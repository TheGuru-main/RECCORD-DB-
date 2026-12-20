"""Four-axis identifier check. Standard library only: runs in Termux with python3.

Run from the repo root: python3 backend/tests/grid4d_check.py
"""

import importlib.util
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("grid4d", ROOT / "backend/app/core/grid4d.py")
g = importlib.util.module_from_spec(spec)
spec.loader.exec_module(g)


def fp(v):
    return {"rows": 8, "cols": 8, "cells": [[v, 0.1, v, v, v] for _ in range(64)]}


square = {"class": "square", "fill": 0.95, "corners": 4, "hull_vertices": 4, "curve_share": 0.0, "straight_ratio": 1.0}
circle = {"class": "circle", "fill": 0.7, "corners": 0, "hull_vertices": 20, "curve_share": 1.0, "straight_ratio": 0.2}
shapes = [circle, square]
a = g.identify("scrape", [3, 5, 9], [1, 2, 3, 200], shapes, fp(0.5))
b = g.identify("scrape", [3, 5, 9], [900, 901, 902], shapes, fp(0.5))
pic = g.identify("pixel", [3, 5, 9], None, [], fp(0.9))
shp = g.identify("shape", [3, 5, 9], None, shapes, None)

checks = {
    "sample helper is StartRow*col/1331^3 times the rescale": abs(g.sample_helper(7, 500) - 7 * 500 / 1331 ** 3) < 1e-15,
    "position axis is the linear cell index": abs(g.position_axis(7, 500) - ((7 - 1) * 1331 + 500 + 1) / (64 * 1331)) < 1e-9,
    "start row follows the GSP formula": g.start_row(10, 5) == ((10 + 5 - 1) % 64) + 1,
    "start row stays in 1..64": all(1 <= g.start_row(l, s) <= 64 for l in range(0, 60) for s in range(0, 60)),
    "all seven axes are in [0, 1]": all(0 <= v <= 1 for v in a["axes"].values()),
    "identifier has the seven axes": set(a["axes"]) == set(g.AXES),
    "angles counts corners over boundary vertices": abs(g.angles_axis(shapes) - 4 / 24) < 1e-9,
    "curves is the mean curved-boundary share": abs(g.curves_axis(shapes) - 0.5) < 1e-9,
    "lines is the mean straight-edge ratio": abs(g.lines_axis(shapes) - 0.6) < 1e-9,
    "scrape favours text": a["weights"]["text"] == max(a["weights"].values()),
    "pixel favours colour": pic["weights"]["colour"] == max(pic["weights"].values()),
    "shape favours shape": shp["weights"]["shape"] == max(shp["weights"].values()),
    "identical identifiers agree fully": g.similarity(a, a) == 1.0,
    "different text lowers the agreement": g.similarity(a, b) < g.similarity(a, a),
    "identifier is result only": a["stored"] is False,
    "detections count shapes by class": g.detections(shapes, None, 2)["shapes"] == {"circle": 1, "square": 1},
    "detections report the line count": g.detections([], None, 4)["texts"] == {"lines": 4},
    "spectral helper: constant chain has its mean in bin 0": abs(g.spectral_profile([5] * 16, 1)[0] - 5.0) < 1e-9,
}
for k, v in checks.items():
    print("PASS" if v else "FAIL", k)
print("ALL PASS" if all(checks.values()) else "SOME FAIL")
sys.exit(0 if all(checks.values()) else 1)
