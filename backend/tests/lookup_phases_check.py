"""Lookup phases check. Standard library only: runs in Termux with python3.

Run from the repo root: python3 backend/tests/lookup_phases_check.py
"""

import importlib.util
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


import types
sys.modules.setdefault("app", types.ModuleType("app"))
sys.modules.setdefault("app.core", types.ModuleType("app.core"))
sys.modules["app.core.lookup_geometry"] = _load("app.core.lookup_geometry", ROOT / "backend/app/core/lookup_geometry.py")
lp = _load("lookup_phases", ROOT / "backend/app/core/lookup_phases.py")

checks = {
    "plural form finds the singular": "discount" in lp.word_forms("discounts"),
    "-ies form finds -y": "city" in lp.word_forms("cities"),
    "exact word scores 1.0": lp.word_quality("discount", "discount") == 1.0,
    "index plural matches a singular query": lp.word_quality("discount", "discounts") == 0.85,
    "query plural matches the stored singular": lp.word_quality("discounts", "discount") == 0.9,
    "unrelated word scores 0": lp.word_quality("discount", "rice") == 0.0,
    "phrase: half the words gives 0.5": lp.phrase_score(["a", "b"], {"a": 1.0}) == 0.5,
    "phrase: every word gives 1.0": lp.phrase_score(["a", "b"], {"a": 1.0, "b": 0.9}) == 1.0,
    "combined full score at the start": lp.combine(1.0, 1.0, 1.0, 1.0) == 1.0,
    "pull halves the score": lp.combine(1.0, 1.0, 1.0, 0.5) == 0.5,
    "no grid cell uses the fixed pull": lp.pull_for(None, (5, 10), 1331) == 0.8,
    "start cell has full pull": lp.pull_for((5, 10), (5, 10), 1331) == 1.0,
    "far cell has lower pull": lp.pull_for((60, 200), (5, 10), 1331) < lp.pull_for((6, 10), (5, 10), 1331),
}
for k, v in checks.items():
    print("PASS" if v else "FAIL", k)
print("ALL PASS" if all(checks.values()) else "SOME FAIL")
sys.exit(0 if all(checks.values()) else 1)
