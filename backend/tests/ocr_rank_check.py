"""OCR ranking helper check. Standard library only: runs in Termux with python3.

Run from the repo root: python3 backend/tests/ocr_rank_check.py
"""

import importlib.util
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("ocr_rank", ROOT / "backend/app/core/ocr_rank.py")
rk = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rk)

checks = {
    "crawl K is 85001": rk.FORWARD_K == 85001,
    "backward K is 5 at D 1": rk.BACKWARD_K == 5 and rk.BACKWARD_D == 1,
    "the entry itself has step zero": rk.crawl_step(100, 100) == 0,
    "a cell ahead has its step": rk.crawl_step(105, 100) == 5,
    "a cell behind wraps forward": rk.crawl_step(10, 100) == (10 - 100) % 85001,
    "the entry ranks 1.0": rk.rank_score(0) == 1.0,
    "the far end ranks 0.0": rk.rank_score(85000) == 0.0,
    "rank falls with step": rk.rank_score(10) > rk.rank_score(20),
    "ranking puts the nearest first": [r["found_at"] for r in rk.rank([{"found_at": 900}, {"found_at": 101}, {"found_at": 100}], 100)] == [100, 101, 900],
    "ranking keeps every result": len(rk.rank([{"found_at": i} for i in range(7)], 0)) == 7,
    "ranking is deterministic": rk.rank([{"found_at": 5}, {"found_at": 3}], 0) == rk.rank([{"found_at": 5}, {"found_at": 3}], 0),
}
for k, v in checks.items():
    print("PASS" if v else "FAIL", k)
print("ALL PASS" if all(checks.values()) else "SOME FAIL")
sys.exit(0 if all(checks.values()) else 1)
