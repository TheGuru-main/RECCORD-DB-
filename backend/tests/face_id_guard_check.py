"""Face ID guard. Standard library only: runs in Termux with python3.

Each character (after NFC and lowercasing, for letters only) must have exactly one index on the grid face.
Symbols keep their exact case, so \d and \D are separate characters with separate IDs.
A conflict fails the check. Placement is not read or changed here.

Run from the repo root: python3 backend/tests/face_id_guard_check.py
"""

import importlib.util
import json
import pathlib
import sys
import unicodedata
from collections import defaultdict

ROOT = pathlib.Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("boards", ROOT / "backend/app/core/boards.py")
b = importlib.util.module_from_spec(spec)
spec.loader.exec_module(b)
face = json.loads((ROOT / "backend/app/core/face_spec.json").read_text(encoding="utf-8"))

def nfc(s):
    return unicodedata.normalize("NFC", s)

ids_for = defaultdict(set)

for code, spec_text in b.BOARDS:
    for i, tok in enumerate(spec_text.split()):
        ids_for[("letter", nfc(tok).lower())].add(b.BOARD_OFFSETS[code] + i)
for lang, letters in b.EXTENSION:
    for tok, idx in b.EXT_INDEX[lang]:
        ids_for[("letter", nfc(tok).lower())].add(idx)

for d in range(10):
    ids_for[("digit", str(d))].add(b.DIGIT_BASE + d)

for key, uid in face.get("digit_uid", {}).items():
    ids_for[("digit", str(key))].add(int(uid))

for key, uid in face.get("symbol_uid", {}).items():
    ids_for[("symbol", nfc(str(key)))].add(int(uid))

conflicts = []
for key, ids in ids_for.items():
    if len(ids) > 1:
        conflicts.append((key, sorted(ids)))

same_index = defaultdict(set)
for key, ids in ids_for.items():
    for i in ids:
        same_index[i].add(key)
for i, keys in same_index.items():
    if len(keys) > 1:
        conflicts.append((("index", i), sorted(keys)))

checks = {
    "every letter has one ID": not any(k[0][0] == "letter" for k in conflicts),
    "every digit has one ID": not any(k[0][0] == "digit" for k in conflicts),
    "every symbol has one ID": not any(k[0][0] == "symbol" for k in conflicts),
    "no index names two characters": not any(k[0][0] == "index" for k in conflicts),
}
for k, v in checks.items():
    print("PASS" if v else "FAIL", k)
for key, detail in conflicts[:30]:
    print("FAIL", key, detail)
print(f"characters checked: {len(ids_for)}")
print("ALL PASS" if not conflicts else f"{len(conflicts)} conflict(s)")
sys.exit(0 if not conflicts else 1)
