"""Lookup geometry check. Standard library only: runs in Termux with python3.

Run from the repo root: python3 backend/tests/lookup_geometry_check.py
"""

import importlib.util
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("lookup_geometry", ROOT / "backend/app/core/lookup_geometry.py")
lg = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lg)

COLS = 428
checks = {
    "same cell has zero distance": lg.cell_distance((5, 10), (5, 10), COLS) == 0,
    "row distance counts in full": lg.cell_distance((8, 10), (5, 10), COLS) == 3,
    "columns wrap: last and first are next to each other": lg.col_gap(0, COLS - 1, COLS) == 1,
    "column gap is half weight": lg.cell_distance((5, 3), (5, 1), COLS) == 1.0,
    "elastic radius is D x K": lg.elastic_radius(3, 5) == 15.0,
    "score is full at the start": lg.cloud_score(1.0, (5, 10), (5, 10), COLS) == 1.0,
    "score falls with distance": lg.cloud_score(1.0, (5, 10), (5, 10), COLS) > lg.cloud_score(1.0, (20, 10), (5, 10), COLS),
    "far hits are still returned, pulled down": 0 < lg.cloud_score(1.0, (64, 200), (5, 10), COLS) < 0.2,
    "exact beats fuzzy at the same cell": lg.lexical_score("exact", "Ada", "ada") > lg.lexical_score("fuzzy", "Ada", "Adam"),
    "one typo in a short name still scores": lg.lexical_score("fuzzy", "Adaa", "Ada") > 0,
    "two typos in a short name score zero": lg.lexical_score("fuzzy", "Ab", "Xy") == 0,
    "prefix scores below exact": lg.lexical_score("prefix", "Ad", "Adam") < lg.lexical_score("exact", "Ad", "Ad"),
}
hits = [
    {"name": "far", "cell": (60, 200), "lexical": 1.0},
    {"name": "near_exact", "cell": (6, 10), "lexical": 1.0},
    {"name": "near_fuzzy", "cell": (6, 10), "lexical": 0.6},
]
start = (5, 10)
ranked = [{**h, "score": lg.cloud_score(h["lexical"], h["cell"], start, COLS)} for h in hits]
ranked.sort(key=lambda h: -h["score"])
checks["near exact ranks first"] = ranked[0]["name"] == "near_exact"
checks["near fuzzy ranks above far exact"] = [h["name"] for h in ranked].index("near_fuzzy") < [h["name"] for h in ranked].index("far")

checks["crawl budget is the configured K"] = len(lg.crawl_budget_cells((5, 10), COLS)) == lg.CRAWL_BUDGET
checks["crawl starts at the search start"] = lg.crawl_budget_cells((5, 10), COLS)[0] == (5, 10)
checks["crawl cells are unique"] = len(set(lg.crawl_budget_cells((5, 10), COLS))) == lg.CRAWL_BUDGET
checks["slices cover the whole 1331 x 64 face"] = sum(len(sl) for sl in lg.crawl_slices((5, 10), 1331)) == 1331 * 64
checks["the face takes 13 slices of 7000"] = len(lg.crawl_slices((5, 10), 1331)) == 13
for k, v in checks.items():
    print("PASS" if v else "FAIL", k)
print("ALL PASS" if all(checks.values()) else "SOME FAIL")
sys.exit(0 if all(checks.values()) else 1)
