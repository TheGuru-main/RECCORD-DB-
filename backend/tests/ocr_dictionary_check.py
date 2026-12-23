"""Default OCR dictionary check. Standard library only: runs in Termux with python3.

Run from the repo root: python3 backend/tests/ocr_dictionary_check.py
"""

import importlib.util
import pathlib
import sys
from collections import Counter

ROOT = pathlib.Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("ocr_dictionary", ROOT / "backend/app/core/ocr_dictionary.py")
od = importlib.util.module_from_spec(spec)
spec.loader.exec_module(od)
b = od.b

items = od.build()

from collections import defaultdict as _dd
_groups = _dd(set)
for _c, _i in items:
    _groups[_i].add(_c)
clashes = [(i, sorted(g)) for i, g in _groups.items()
           if len(g) > 1 and i != b.OTHER_INDEX and len({x.lower() for x in g}) > 1]
SYMBOL_CHARS = set(od.FACE_SYMBOLS)

from collections import defaultdict
by_index = defaultdict(set)
for c, i in items:
    by_index[i].add(c)
clashes = []
for i, group in by_index.items():
    if len(group) < 2:
        continue
    letters = {c.lower() for c in group if c.isalpha()}
    others = {c for c in group if not c.isalpha()}
    ok = (len(letters) <= 1) and (not letters or not others) and (not others or all(c in od.PUNCTUATION or c == " " for c in others) or letters == set())
    if not ok or (not letters and len(others) > 1 and i != b.OTHER_INDEX):
        clashes.append((i, sorted(group)))
chars = [c for c, _ in items]
idxs = [i for _, i in items]
ext_end = b.EXT_END

checks = {
    "no character appears twice": len(chars) == len(set(chars)),
    "no index is shared by two different letters": not clashes,
    "grid indices are inside the alphabet range": all(i < ext_end for c, i in items if c not in SYMBOL_CHARS),
    "no index is shared except case variants and OTHER": not clashes,
    "digits map to digit indices": all(od.charmap(items)[str(d)] == b.DIGIT_BASE + d for d in range(10)),
    "dictionary is not empty": len(chars) > 300,
    "every language block has characters in the dictionary": all(
        any(c in set(od.charmap(items)) for c in "".join(spec.split()).replace(" ", "")[:4]) for _, spec in b.BOARDS
    ),
    "uppercase Latin maps to the lowercase index": od.charmap(items).get("A") == od.charmap(items).get("a"),
    "keys file has one character per line": len(od.keys_text(items).splitlines()) == len(items),
}

dupes = [c for c, n in Counter(od.keys_text(items).splitlines()).items() if n > 1]
checks["no duplicate lines in keys.txt"] = not dupes

for k, v in checks.items():
    print("PASS" if v else "FAIL", k)
print(f"characters in the dictionary: {len(items)}")
print("ALL PASS" if all(checks.values()) else "SOME FAIL")
sys.exit(0 if all(checks.values()) else 1)
