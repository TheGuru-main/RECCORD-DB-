"""Duplicate check for the alphabet stack. Standard library only: runs in Termux with python3.

Conflicts (fail): two letters sharing an index, a letter repeated inside one board, a letter repeated
inside one extension language, a symbol key repeated after normalisation, letters overlapping digits or OTHER.
Information (no fail): the same letter used by several languages, which is expected because each
language has its own index block.
"""

import importlib.util
import json
import pathlib
import sys
import unicodedata
from collections import Counter, defaultdict

ROOT = pathlib.Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("boards", ROOT / "backend/app/core/boards.py")
b = importlib.util.module_from_spec(spec)
spec.loader.exec_module(b)
face = json.loads((ROOT / "backend/app/core/face_spec.json").read_text(encoding="utf-8"))

def nfc(s):
    return unicodedata.normalize("NFC", s).lower()

fails, info = [], []

idx_owner = {}
def claim(index, who):
    if index in idx_owner:
        fails.append(f"index {index} used by {idx_owner[index]} and {who}")
    else:
        idx_owner[index] = who

for code, spec_text in b.BOARDS:
    letters = [nfc(t) for t in spec_text.split()]
    dup = [k for k, v in Counter(letters).items() if v > 1]
    if dup:
        fails.append(f"board {code} repeats {dup}")
    for i, t in enumerate(letters):
        claim(b.BOARD_OFFSETS[code] + i, f"board {code}:{t}")

for lang, letters in b.EXTENSION:
    norm = [nfc(t) for t in letters]
    dup = [k for k, v in Counter(norm).items() if v > 1]
    if dup:
        fails.append(f"extension {lang} repeats {dup}")
    for tok, idx in b.EXT_INDEX[lang]:
        claim(idx, f"extension {lang}:{tok}")

for d in range(10):
    claim(b.DIGIT_BASE + d, f"digit {d}")
claim(b.OTHER_INDEX, "OTHER")

sym_norm = defaultdict(list)
for key in face.get("symbol_uid", {}):
    sym_norm[nfc(key)].append(key)
for norm, keys in sym_norm.items():
    if len(keys) > 1:
        fails.append(f"symbol {norm!r} appears as {keys}")

letter_langs = defaultdict(set)
for code, spec_text in b.BOARDS:
    for t in spec_text.split():
        letter_langs[nfc(t)].add(code)
for lang, letters in b.EXTENSION:
    for t in letters:
        letter_langs[nfc(t)].add(lang)
shared = {k: sorted(v) for k, v in letter_langs.items() if len(v) > 1}
info.append(f"{len(shared)} letters are used by more than one language (expected; each language has its own index)")
for k in sorted(shared, key=lambda x: -len(shared[x]))[:8]:
    info.append(f"  {k!r}: {', '.join(shared[k])}")

print("PASS no index is shared" if not any("index" in f for f in fails) else "FAIL indexes shared")
print("PASS no letter repeats inside a board or extension" if not any(("board" in f or "extension" in f) and "repeats" in f for f in fails) else "FAIL repeats inside a board")
print("PASS no symbol repeats after normalisation" if not any(f.startswith("symbol") for f in fails) else "FAIL symbols repeat")
print("PASS letters do not overlap digits or OTHER" if not any("digit" in f or "OTHER" in f for f in fails) else "FAIL digit or OTHER overlap")
for line in info:
    print("INFO", line)
for f in fails:
    print("FAIL", f)
print("ALL PASS" if not fails else f"{len(fails)} conflict(s)")
sys.exit(0 if not fails else 1)
