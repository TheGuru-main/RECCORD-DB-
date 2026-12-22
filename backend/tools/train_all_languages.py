"""Batch trainer for all 31 RUID OCR languages in Google Colab.
Usage in Colab:
  python3 backend/tools/build_ocr_keys.py
  python3 backend/tools/train_all_languages.py --steps 1500
"""
from __future__ import annotations
import argparse
import subprocess
import sys
from pathlib import Path

LANGS = [
    "en", "fr", "es", "pt", "de", "it", "nl", "tr", "sw", "yo", "ha", "ig",
    "ru", "el", "ar", "bn", "cs", "da", "fi", "he", "hi", "id", "ja", "ko",
    "no", "pl", "sv", "th", "uk", "vi", "zh",
]

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--steps", type=int, default=1500)
    ap.add_argument("--batch", type=int, default=32)
    args = ap.parse_args()
    root = Path(__file__).resolve().parents[2]
    subprocess.run([sys.executable, str(root / "backend/tools/build_ocr_keys.py")], check=True)
    for lang in LANGS:
        print(f"=== Training {lang} ({args.steps} steps) ===", flush=True)
        subprocess.run(
            [sys.executable, str(root / "backend/tools/train_recogniser.py"), "--lang", lang, "--steps", str(args.steps), "--batch", str(args.batch)],
            check=True,
        )

if __name__ == "__main__":
    main()
