"""Wordbud limits check. Standard library only: runs in Termux with python3.

Run from the repo root: python3 backend/tests/wordbud_limits_check.py
"""

import importlib.util
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("wordbud_limits", ROOT / "backend/app/core/wordbud_limits.py")
wl = importlib.util.module_from_spec(spec)
spec.loader.exec_module(wl)

checks = {
    "empty text has no words or lines": wl.count("") == (0, 0),
    "words are counted by whitespace": wl.count("one two  three") == (3, 1),
    "each new line counts as a line": wl.count("a\nb\nc")[1] == 3,
    "a blank line counts as a line": wl.count("a\n\nb")[1] == 3,
    "warning at 90 percent of words": wl.face_status(90_000, 0)["warn"] is True,
    "no warning below 90 percent": wl.face_status(89_999, 0)["warn"] is False,
    "warning at 90 percent of lines": wl.face_status(0, 6_750)["warn"] is True,
    "full at the word limit": wl.face_status(100_000, 0)["full"] is True,
    "full at the line limit": wl.face_status(0, 7_500)["full"] is True,
    "not full below both limits": wl.face_status(99_999, 7_499)["full"] is False,
    "short text stays in one face": wl.split_into_faces("hello world") == ["hello world"],
    "empty text is one empty face": wl.split_into_faces("") == [""],
    "a long text splits into faces within the line limit": all(
        len(f.split("\n")) <= 7_500 for f in wl.split_into_faces("x\n" * 20_000)),
    "splitting never cuts a line": "\n".join(wl.split_into_faces("a\nb\nc")) == "a\nb\nc",
    "draft save is 3.5 seconds": wl.DRAFT_SAVE_DELAY_MS == 3_500,
    "snapshot is due when none exists and changes are unsaved": wl.snapshot_due(None, 10.0, True, False) is True,
    "no snapshot without unsaved changes": wl.snapshot_due(None, 10.0, False, False) is False,
    "snapshot waits 5 minutes": wl.snapshot_due(0.0, 299.0, True, False) is False,
    "snapshot due after 5 minutes": wl.snapshot_due(0.0, 300.0, True, False) is True,
    "saved work is never snapshot over": wl.snapshot_due(0.0, 999.0, True, True) is False,
    "unsaved snapshot replaces the previous unsaved one": wl.snapshot_replaces_previous(False) is True,
    "saved version is not replaced": wl.snapshot_replaces_previous(True) is False,
}
for k, v in checks.items():
    print("PASS" if v else "FAIL", k)
print("ALL PASS" if all(checks.values()) else "SOME FAIL")
sys.exit(0 if all(checks.values()) else 1)
