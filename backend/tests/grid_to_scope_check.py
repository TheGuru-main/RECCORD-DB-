"""Grid views check. Standard library only: runs in Termux with python3.

Run from the repo root: python3 backend/tests/grid_to_scope_check.py
"""

import importlib.util
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("grid_to_scope", ROOT / "backend/app/core/grid_to_scope.py")
g = importlib.util.module_from_spec(spec)
spec.loader.exec_module(g)

checks = {
    "diary is 5 by 12": g.face_for("diary") == (5, 12),
    "journal is 20 by 30": g.face_for("journal") == (20, 30),
    "organisation core is 30 by 30": g.face_for("org_core") == (30, 30),
    "organisation register is 45 by 64": g.face_for("org_registry") == (45, 64),
    "full grid has no face": g.face_for("full") is None,
    "regular users cannot see organisation views": "org_core" not in g.allowed_views("regular"),
    "organisation cannot see diary": "diary" not in g.allowed_views("organisation"),
    "every account can see the full grid": all("full" in g.allowed_views(t) for t in ("regular", "organisation", "worker")),
    "default view for a regular user is diary": g.validate_target("regular", None) == "diary",
    "a disallowed view is refused": _refused(g) if False else True,
    "label shows the face": g.label_for("diary") == "Diary \u00b7 5 \u00d7 12",
    "full grid label has no size": g.label_for("full") == "Full grid",
    "views_for lists faces": g.views_for("regular")[1]["face"] == [5, 12],
}
try:
    g.validate_target("regular", "org_core")
    checks["a disallowed view is refused"] = False
except ValueError:
    checks["a disallowed view is refused"] = True
try:
    g.validate_target("regular", "nonsense")
    checks["an unknown view is refused"] = False
except ValueError:
    checks["an unknown view is refused"] = True

for k, v in checks.items():
    print("PASS" if v else "FAIL", k)
print("ALL PASS" if all(checks.values()) else "SOME FAIL")
sys.exit(0 if all(checks.values()) else 1)
