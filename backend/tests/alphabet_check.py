"""Alphabet index check. Standard library only: runs in Termux with python3.

Run from the repo root: python3 backend/tests/alphabet_check.py
"""

import json
import pathlib
import sys

spec = json.loads(pathlib.Path("backend/app/core/face_spec.json").read_text(encoding="utf-8"))
letters = spec["letters"]
checks = {
    "face spec has the width": spec["width"] == 1331,
    "spec covers English": "en" in letters and "a" in letters["en"],
    "spec covers French": "fr" in letters,
    "spec covers Portuguese": "pt" in letters,
    "spec covers Russian": "ru" in letters,
    "spec covers Greek": "el" in letters,
    "spec covers Arabic": "ar" in letters,
    "every letter has an index": all(isinstance(v, int) for lang in letters.values() for v in lang.values()),
}
for k, v in checks.items():
    print("PASS" if v else "FAIL", k)
print("ALL PASS" if all(checks.values()) else "SOME FAIL")
sys.exit(0 if all(checks.values()) else 1)
