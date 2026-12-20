"""OCR languages: the 31 languages of the alphabet board, and the model directory for each.

A language uses its own recognition model when backend/models/ocr/<code>/ holds rec.onnx and keys.txt.
Otherwise it uses the default dictionary in backend/models/ocr/default/, and the language list says so.
"""

from __future__ import annotations

from pathlib import Path

MODEL_DIR = Path(__file__).resolve().parents[2] / "models" / "ocr"
DEFAULT_DIR = MODEL_DIR / "default"

LANGUAGES = {
    "en": "English", "fr": "French", "es": "Spanish", "pt": "Portuguese", "de": "German",
    "it": "Italian", "nl": "Dutch", "tr": "Turkish", "sw": "Swahili", "yo": "Yoruba",
    "ha": "Hausa", "ig": "Igbo", "ru": "Russian", "el": "Greek", "ar": "Arabic",
    "bn": "Bengali", "cs": "Czech", "da": "Danish", "fi": "Finnish", "he": "Hebrew",
    "hi": "Hindi", "id": "Indonesian", "ja": "Japanese", "ko": "Korean", "no": "Norwegian",
    "pl": "Polish", "sv": "Swedish", "th": "Thai", "uk": "Ukrainian", "vi": "Vietnamese",
    "zh": "Chinese (pinyin)",
}


def normalise(code: str | None) -> str:
    c = (code or "en").lower().split("-")[0]
    return c if c in LANGUAGES else "en"


def own_model(code: str) -> bool:
    return (MODEL_DIR / normalise(code) / "rec.onnx").is_file()


def model_files(code: str) -> tuple:
    d = MODEL_DIR / normalise(code) if own_model(code) else DEFAULT_DIR
    return d / "rec.onnx", d / "keys.txt"


def has_model(code: str) -> bool:
    onnx, keys = model_files(code)
    return onnx.is_file() and keys.is_file()


def engine_params(code: str) -> dict | None:
    if not has_model(code):
        return None
    onnx, keys = model_files(code)
    return {"Rec.model_path": str(onnx), "Rec.rec_keys_path": str(keys)}


def language_list() -> list:
    return [{"code": c, "name": n, "model": has_model(c), "own_model": own_model(c)} for c, n in LANGUAGES.items()]
