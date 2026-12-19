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

checks = {
    "sample reduces to StartRow * column / 1331^3": abs(g.sample_value(7, 500) - 7 * 500 / 1331 ** 3) < 1e-15,
    "sample is zero at column zero": g.sample_value(12, 0) == 0,
    "start row follows the GSP formula": g.start_row(10, 5) == ((10 + 5 - 1) % 64) + 1,
    "start row wraps inside 1..64": all(1 <= g.start_row(l, s) <= 64 for l in range(0, 80) for s in range(0, 80)),
    "row axis is in [0, 1)": 0 <= g.axes(64, 0, 0, 1, 0)[0] < 1,
    "column axis is in [0, 1)": 0 <= g.axes(1, 1330, 0, 1, 0)[1] < 1,
    "replica axis is in [0, 1)": 0 <= g.axes(1, 0, 0, 1, 4)[3] < 1,
    "axes are deterministic": g.axes(9, 200, 3, 26, 2) == g.axes(9, 200, 3, 26, 2),
    "signature length is bins": len(g.fourier_signature([1, 2, 3, 4], bins=8)) == 8,
    "constant chain has energy only in bin 0": g.fourier_signature([5] * 16, bins=4)[1:] == [0.0, 0.0, 0.0],
    "constant chain bin 0 is the mean": abs(g.fourier_signature([5] * 16, bins=1)[0] - 5.0) < 1e-9,
    "identical identifiers are distance zero": g.distance(
        g.identify(index_chain=[1, 2, 3], row=5, column=9, first_index=1, letter_span=26, replica=0)["axes"],
        g.identify(index_chain=[1, 2, 3], row=5, column=9, first_index=1, letter_span=26, replica=0)["axes"]) == 0,
    "different names give a different signature": g.fourier_signature([1, 2, 3]) != g.fourier_signature([3, 2, 1]),
    "identify marks the signature as a placeholder": g.identify(index_chain=[1], row=1, column=0, first_index=0,
                                                              letter_span=1, replica=0)["signature_method"] == "placeholder-dft",
}
for k, v in checks.items():
    print("PASS" if v else "FAIL", k)
print("ALL PASS" if all(checks.values()) else "SOME FAIL")
sys.exit(0 if all(checks.values()) else 1)
