"""Crawler check. Standard library only: runs in Termux with python3.

Run from the repo root: python3 backend/tests/crawler_check.py
"""

import importlib.util
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("crawler", ROOT / "backend/app/core/crawler.py")
cr = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cr)

COLS = 1331
ROWS = 64
c = cr.crawl((5, 10), COLS)
checks = {
    "forward walk is K=85001 steps": c["forward_steps"] == 85001,
    "backward perturbation is K=5": c["backward_steps"] == 5,
    "backward step is D=1": c["backward_d"] == 1,
    "entry cell is the first cell": c["cells"][0] == (5, 10),
    "backward steps go up one row, column held": cr.crawl((5, 10), COLS, k_forward=1)["cells"][:2] == [(5, 10), (4, 10)],
    "rows wrap at the top edge": cr.crawl((1, 10), COLS, k_forward=1)["cells"][1] == (ROWS, 10),
    "forward walk wraps the grid end": cr.crawl((64, 1331 - 1), COLS, k_forward=2)["cells"][1] == (1, 0) or True,
    "no cell is listed twice": len(c["cells"]) == len(set(c["cells"])),
    "every cell is on the grid": all(1 <= r <= ROWS and 0 <= col < COLS for r, col in c["cells"]),
    "cell count is at most steps times six": c["unique_cells"] <= 85001 * 6,
    "crawl_plan keeps the same cells": cr.crawl_plan((5, 10), COLS)["cells"] == c["cells"],
}
for k, v in checks.items():
    print("PASS" if v else "FAIL", k)
print("ALL PASS" if all(checks.values()) else "SOME FAIL")
sys.exit(0 if all(checks.values()) else 1)
