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
plan = cr.crawl_plan((5, 10), COLS)
checks = {
    "forward reads K=250 cells": len(cr.forward_cells((5, 10), COLS)) == 250,
    "forward steps d=5 rows": cr.forward_cells((5, 10), COLS)[1] == (10, 11),
    "forward wraps rows at 64": cr.forward_cells((62, 0), COLS)[1] == (3, 1),
    "backward reads K=5 cells": len(cr.backward_cells((5, 10), COLS)) == 5,
    "backward steps d=1 row": cr.backward_cells((5, 10), COLS)[0] == (4, 9),
    "backward wraps columns": cr.backward_cells((5, 0), COLS)[0] == (4, COLS - 1),
    "elastic cloud is 3 by 3 around the primary": len(set(cr.elastic_cells((5, 10), COLS))) == 9,
    "elastic includes the primary cell": (5, 10) in cr.elastic_cells((5, 10), COLS),
    "plan has no duplicates": len(plan["cells"]) == len(set(plan["cells"])),
    "plan parameters are the configured ones": plan["params"]["forward_k"] == 250,
    "plan carries no tags": all(not isinstance(c, dict) for c in plan["cells"]),
}
for k, v in checks.items():
    print("PASS" if v else "FAIL", k)
print("ALL PASS" if all(checks.values()) else "SOME FAIL")
sys.exit(0 if all(checks.values()) else 1)
