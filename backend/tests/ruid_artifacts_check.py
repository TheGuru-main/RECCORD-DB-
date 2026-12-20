"""Ruid artifacts check. Standard library only: runs in Termux with python3.

Run from the repo root: python3 backend/tests/ruid_artifacts_check.py
"""

import importlib.util
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("ruid_artifacts", ROOT / "backend/app/core/ruid_artifacts.py")
ra = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ra)

p = ra.palette()
hexes = [c["hex"] for c in p]
reading = ra.reading_subset(p)
checks = {
    "palette has 700 hue colours plus 8 neutrals": len(p) == 708,
    "every colour is unique": len(set(hexes)) == len(hexes),
    "indices run in order": [c["index"] for c in p] == list(range(len(p))),
    "palette is deterministic": ra.palette() == p,
    "black has zero luminance": ra.luminance((0, 0, 0)) == 0,
    "white has luminance one": abs(ra.luminance((255, 255, 255)) - 1.0) < 1e-6,
    "black against white is 21:1": ra.contrast((0, 0, 0), (255, 255, 255)) == 21.0,
    "contrast is symmetric": ra.contrast((10, 200, 30), (240, 20, 90)) == ra.contrast((240, 20, 90), (10, 200, 30)),
    "neutrals include black, dark and light": all(n in {c["name"] for c in p} for n in ("black", "dark", "light")),
    "reading subset is not empty": len(reading) > 100,
    "every reading colour meets the 4.5 rule": all(c["contrast_white"] >= 4.5 or c["contrast_black"] >= 4.5 for c in reading),
    "mid-grey passes against black (5.3:1)": any(c["name"] == "mid-grey" and c["contrast_black"] >= 4.5 for c in reading),
    "mixing is symmetric": ra.mix_hex("#102030", "#e0f0ff") == ra.mix_hex("#e0f0ff", "#102030"),
    "mixing a colour with itself returns it": ra.mix_hex("#336699", "#336699") == "#336699",
    "identifier spec names Ruid": ra.identifier_spec()["name"] == "Ruid",
}
for k, v in checks.items():
    print("PASS" if v else "FAIL", k)
print("ALL PASS" if all(checks.values()) else "SOME FAIL")
sys.exit(0 if all(checks.values()) else 1)
