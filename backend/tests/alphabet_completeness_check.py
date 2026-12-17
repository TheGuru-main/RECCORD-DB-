"""Alphabet completeness check. Standard library only: runs in Termux with python3.

Every letter in the grid face's alphabet, for each language, must be addressable: it must map to
its own index, not to OTHER. Indices may differ from the face; completeness is what is checked.

Run from the repo root: python3 backend/tests/alphabet_completeness_check.py
"""

import importlib.util
import json
import pathlib
import sys
import unicodedata

ROOT = pathlib.Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("boards", ROOT / "backend/app/core/boards.py")
b = importlib.util.module_from_spec(spec)
spec.loader.exec_module(b)

face = json.loads((ROOT / "backend/app/core/face_spec.json").read_text(encoding="utf-8"))
face_letters = {lang: {unicodedata.normalize("NFC", ch).lower() for ch in letters}
                for lang, letters in face["letters"].items()}

checks = {}
checks["base offsets unchanged (en a = 0, fr a = 26)"] = (
    b.BOARD_OFFSETS["en"] == 0 and b.BOARD_OFFSETS["fr"] == 26)
checks["OTHER and digits sit after the base letters"] = (
    b.DIGIT_BASE == b.BOARD_LETTERS and b.OTHER_INDEX == b.BOARD_LETTERS + 10)
checks["extension starts after OTHER"] = b.EXT_BASE == b.PLATFORM_COLS

missing = []
for lang, letters in face_letters.items():
    for ch in sorted(letters):
        idx = b.letter_chain(ch, lang)
        if idx == [b.OTHER_INDEX] or len(idx) != 1:
            missing.append((lang, ch, idx))
checks["every face letter is addressable in its language"] = not missing

all_idx = []
for code, spec_text in b.BOARDS:
    off = b.BOARD_OFFSETS[code]
    all_idx += [off + i for i in range(len(spec_text.split()))]
for code, pairs in b.EXT_INDEX.items():
    all_idx += [i for _, i in pairs]
checks["extension ends inside the 1331-column face"] = b.EXT_END <= 1331
checks["no two letters share an index"] = len(all_idx) == len(set(all_idx))
checks["every face language is addressable"] = set(face_letters) <= set(b._MATCHERS)

for k, v in checks.items():
    print("PASS" if v else "FAIL", k)
for lang, ch, idx in missing[:20]:
    print("  not addressable:", lang, ch, idx)
print("ALL PASS" if all(checks.values()) else "SOME FAIL")
sys.exit(0 if all(checks.values()) else 1)
