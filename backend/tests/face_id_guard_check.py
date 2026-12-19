"""Face ID guard. Standard library only: runs in Termux with python3.

Rule, applied within each alphabet (language block):
  - each character has exactly one ID;
  - each ID names exactly one character.
The same letter in different languages has a different ID by design; that is allowed.
RECCORD digits and the Accodite face digits may differ; that is allowed. Symbols are checked against the face.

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
char_for = defaultdict(set)

for code, spec_text in b.BOARDS:
    for i, tok in enumerate(spec_text.split()):
        key = (code, nfc(tok).lower())
        ids_for[key].add(b.BOARD_OFFSETS[code] + i)
for lang, letters in b.EXTENSION:
    for tok, idx in b.EXT_INDEX[lang]:
        key = (lang, nfc(tok).lower())
        ids_for[key].add(idx)

for code, spec_text in b.BOARDS:
    for i, tok in enumerate(spec_text.split()):
        char_for[b.BOARD_OFFSETS[code] + i].add((code, nfc(tok).lower()))
for lang, letters in b.EXTENSION:
    for tok, idx in b.EXT_INDEX[lang]:
        char_for[idx].add((lang, nfc(tok).lower()))

for d in range(10):
    char_for[b.DIGIT_BASE + d].add(("digits", str(d)))
    ids_for[("digits", str(d))].add(b.DIGIT_BASE + d)

for key, uid in face.get("symbol_uid", {}).items():
    ids_for[("symbols", nfc(str(key)))].add(int(uid))
    char_for[("face-symbol", int(uid))].add(("symbols", nfc(str(key))))

conflicts = []
for key, ids in ids_for.items():
    if len(ids) > 1:
        conflicts.append(("one character, two IDs", key, sorted(ids)))
for idx, chars in char_for.items():
    if len(chars) > 1:
        conflicts.append(("one ID, two characters", idx, sorted(chars)))

checks = {
    "one ID per character in each alphabet": not any(c[0] == "one character, two IDs" for c in conflicts),
    "one character per ID": not any(c[0] == "one ID, two characters" for c in conflicts),
}
for k, v in checks.items():
    print("PASS" if v else "FAIL", k)
for kind, key, detail in conflicts[:30]:
    print("FAIL", kind, key, detail)
print(f"characters checked: {len(ids_for)}")
print("ALL PASS" if not conflicts else f"{len(conflicts)} conflict(s)")
sys.exit(0 if not conflicts else 1)
