"""Lexical check. Standard library only: runs in Termux with python3.

Run from the repo root: python3 backend/tests/lookup_geometry_check.py
"""

import importlib.util
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("lookup_geometry", ROOT / "backend/app/core/lookup_geometry.py")
lg = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lg)

checks = {
    "exact match scores 1.0": lg.lexical_score("exact", "Ada", "ada") == 1.0,
    "exact beats fuzzy": lg.lexical_score("exact", "Ada", "ada") > lg.lexical_score("fuzzy", "Ada", "Adam"),
    "one typo in a short name still scores": lg.lexical_score("fuzzy", "Adaa", "Ada") > 0,
    "two typos in a short name score zero": lg.lexical_score("fuzzy", "Ab", "Xy") == 0,
    "prefix scores below exact": lg.lexical_score("prefix", "Ad", "Adam") < lg.lexical_score("exact", "Ad", "Ad"),
}
for k, v in checks.items():
    print("PASS" if v else "FAIL", k)
print("ALL PASS" if all(checks.values()) else "SOME FAIL")
sys.exit(0 if all(checks.values()) else 1)
