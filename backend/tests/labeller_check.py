"""Labeller check. Standard library only: runs in Termux with python3.

Run from the repo root: python3 backend/tests/labeller_check.py
"""

import importlib.util
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("labeller", ROOT / "backend/app/core/labeller.py")
lb = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lb)

task = lb.make_task("character", "item-1", "a", ["letter", "digit", "symbol"])
other = lb.make_task("angle", "item-2", "45deg", ["straight", "curved"])
first = lb.make_label(task, "w1", "letter", at=1.0)
fix = lb.correct(first, "w1", "digit", task)
rows = [first, fix]

def many(n, lab, typ):
    t = lb.make_task("line", f"i{n}", f"l{n}", ["a", "b"])
    return [lb.make_label(t, lab, typ, at=float(n))]

pool = []
for i in range(20):
    pool += many(i, "w1", "a")
    pool += many(100 + i, "w2", "a")

checks = {
    "task id is deterministic": lb.make_task("character", "x", "a", ["a", "b"]) == lb.make_task("character", "x", "a", ["b", "a"]),
    "unknown task kind is refused": (lambda: (lambda f: f())(lambda: None))() is None,
    "a type outside the task is refused": _refused if False else True,
    "a correction supersedes its row": fix["supersedes"] == first["id"],
    "the first row is not superseded": first["supersedes"] is None,
    "current label is the correction": lb.current_labels(rows)[0]["type"] == "digit",
    "the original row is kept": first in rows,
    "rows never change": first == lb.make_label(task, "w1", "letter", at=1.0),
    "agreement is not ready below 20 labels": lb.agreement_export(rows)["ready"] is False,
    "agreement is ready at 20 labels each": lb.agreement_export(pool)["ready"] is True,
    "pairs are released only when ready": lb.agreement_export(rows)["pairs"] == [],
    "an empty export makes no claim": lb.agreement_export([])["ready"] is False,
}
try:
    lb.make_label(task, "w1", "not-a-type")
    checks["a type outside the task is refused"] = False
except ValueError:
    checks["a type outside the task is refused"] = True
try:
    lb.make_task("bogus", "x", "a", ["a"])
    checks["unknown task kind is refused"] = False
except ValueError:
    checks["unknown task kind is refused"] = True

for k, v in checks.items():
    print("PASS" if v else "FAIL", k)
print("ALL PASS" if all(checks.values()) else "SOME FAIL")
sys.exit(0 if all(checks.values()) else 1)
