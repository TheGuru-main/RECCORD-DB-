"""Ownership check. Standard library only: runs in Termux with python3.

Each quantity has one owner. This test fails if a non-owner file defines the owner's formula again.
Run from the repository root: python3 backend/tests/ownership_check.py
"""
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2] / "backend" / "app" / "core"

OWNED = {
    "H1 linear position (cell index plus one over 64 x 1331)": (
        "ruid_formulas.py", r"\(cell_index_0\(row_1, col_0\) \+ 1\) / TOTAL_CELLS"),
    "mean alphabet index over span": (
        "ruid_formulas.py", r"sum\(chain\) / len\(chain\)\) / span"),
    "Michelson contrast": (
        "ruid_formulas.py", r"\(hi - lo\) / \(hi \+ lo\)"),
    "Redmean palette distance": (
        "ruid_formulas.py", r"2 \+ rmean / 256"),
}
ALLOWED_READERS = {
    "H1 linear position (cell index plus one over 64 x 1331)": ["ruid_formulas.py"],
    "mean alphabet index over span": ["ruid_formulas.py"],
    "Michelson contrast": ["ruid_formulas.py"],
    "Redmean palette distance": ["ruid_formulas.py", "pixel_grid.py"],
}

failures = []
for quantity, (owner, pattern) in OWNED.items():
    for f in sorted(ROOT.glob("*.py")):
        text = f.read_text(encoding="utf-8")
        hits = len(re.findall(pattern, text))
        if f.name == owner:
            if hits != 1:
                failures.append(f"{quantity}: owner {owner} has {hits} definitions (expected 1)")
        elif hits and f.name not in ALLOWED_READERS[quantity]:
            failures.append(f"{quantity}: recomputed in {f.name}")

for msg in failures:
    print("FAIL", msg)
print("ALL PASS" if not failures else f"{len(failures)} duplicate computation(s)")
sys.exit(0 if not failures else 1)
