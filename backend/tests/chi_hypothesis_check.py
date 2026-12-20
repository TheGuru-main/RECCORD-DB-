"""Chi-square hypothesis check. Standard library only: runs in Termux with python3.

Run from the repo root: python3 backend/tests/chi_hypothesis_check.py
"""

import importlib.util
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("chi", ROOT / "backend/app/core/chi_hypothesis.py")
ch = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ch)

agree = [("a", "circle")] * 30 + [("b", "circle")] * 28 + [("a", "square")] * 2 + [("b", "square")] * 3 + [("a", "circle")] * 0 + [("b", "square")] * 0
agree = agree + [("a", "square")] * 0
random_ = [("a", "circle")] * 10 + [("a", "square")] * 10 + [("b", "circle")] * 10 + [("b", "square")] * 10

checks = {
    "identical choices reject the null": ch.test(agree)["reject_null"] is True,
    "even mixing does not reject": ch.test(random_)["reject_null"] is False,
    "statistic is zero when no association": ch.chi_square([[10, 10], [10, 10]])[0] == 0.0,
    "degrees of freedom for 2x2 is 1": ch.chi_square([[10, 10], [10, 10]])[1] == 1,
    "critical value for df 1 at 0.05 is 3.841": ch.CRITICAL[0.05][1] == 3.841,
    "one labeller cannot be tested": ch.test([("a", "circle"), ("a", "square")])["reject_null"] is False,
    "one type cannot be tested": ch.test([("a", "circle"), ("b", "circle")])["reject_null"] is False,
    "keep_types keeps agreed types": "circle" in ch.keep_types(agree)["kept"],
    "keep_types drops types with one labeller": "rare" in ch.keep_types(agree + [("a", "rare")])["dropped"],
    "table counts every decision": sum(sum(r) for r in ch.table(agree)[2]) == len(agree),
    "test is deterministic": ch.test(agree) == ch.test(agree),
}
for k, v in checks.items():
    print("PASS" if v else "FAIL", k)
print("ALL PASS" if all(checks.values()) else "SOME FAIL")
sys.exit(0 if all(checks.values()) else 1)
