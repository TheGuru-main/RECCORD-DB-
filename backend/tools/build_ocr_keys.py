"""Write the default OCR dictionary files. Standard library only: run in Termux with python3.

Writes backend/models/ocr/default/keys.txt (one character per line, in index order) and charmap.json
(character -> alphabet index). Run from the repo root: python3 backend/tools/build_ocr_keys.py
"""

import importlib.util
import json
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("ocr_dictionary", ROOT / "backend/app/core/ocr_dictionary.py")
od = importlib.util.module_from_spec(spec)
spec.loader.exec_module(od)

items = od.build()
out = ROOT / "backend/models/ocr/default"
out.mkdir(parents=True, exist_ok=True)
(out / "keys.txt").write_text(od.keys_text(items), encoding="utf-8")
(out / "charmap.json").write_text(json.dumps(od.charmap(items), ensure_ascii=False, indent=1), encoding="utf-8")
print(f"wrote {len(items)} characters to {out}")
