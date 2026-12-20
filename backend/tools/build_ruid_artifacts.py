"""Write Ruid's artifacts next to rec.onnx and keys.txt. Standard library only.

Run from the repo root: python3 backend/tools/build_ruid_artifacts.py
Writes backend/models/ocr/ruid/palette.json, reading_palette.json and identifier_spec.json.
"""

import importlib.util
import json
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("ruid_artifacts", ROOT / "backend/app/core/ruid_artifacts.py")
ra = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ra)

out = ROOT / "backend/models/ocr/ruid"
out.mkdir(parents=True, exist_ok=True)
full = ra.palette()
(out / "palette.json").write_text(json.dumps(full, indent=1), encoding="utf-8")
(out / "reading_palette.json").write_text(json.dumps(ra.reading_subset(full), indent=1), encoding="utf-8")
(out / "identifier_spec.json").write_text(json.dumps(ra.identifier_spec(), indent=1), encoding="utf-8")
print(f"wrote palette ({len(full)}), reading subset ({len(ra.reading_subset(full))}) and identifier spec to {out}")
