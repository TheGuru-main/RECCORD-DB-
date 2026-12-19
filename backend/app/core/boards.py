"""Language boards for the platform grid.

Each base board lists its letters in alphabetical order, separated by spaces. A letter can be a
digraph (ch, gb, sh, ts, ...) and counts as one letter.

Indices: base letters take their board offset plus their position. Digits take DIGIT_BASE + d.
OTHER_INDEX takes symbols and unlisted characters.

Extension block: every letter the grid face carries for a language but the base board lacks, and
every letter of the alphabets that have no base board. These come from face_spec.json at import
time, sorted by code point, and take indices after OTHER. No existing index moves. Index numbers
only identify a letter; they need not match any other grid. No folding.
"""

from __future__ import annotations

import json
import unicodedata
from pathlib import Path

LATIN_26 = "a b c d e f g h i j k l m n o p q r s t u v w x y z"

BOARDS: tuple[tuple[str, str], ...] = (
    ("en", LATIN_26),
    ("fr", LATIN_26),
    ("es", "a b c d e f g h i j k l m n ñ o p q r s t u v w x y z"),
    ("pt", LATIN_26),
    ("de", "a ä b c d e f g h i j k l m n o ö p q r s ß t u ü v w x y z"),
    ("it", LATIN_26),
    ("nl", LATIN_26),
    ("tr", "a b c ç d e f g ğ h ı i j k l m n o ö p r s ş t u ü v y z"),
    ("sw", "a b ch d e f g h i j k l m n ng ny o p r s sh t th u v w y z"),
    ("yo", "a b d e ẹ f g gb h i j k l m n o ọ p r s ṣ t u w y"),
    ("ha", "a b ɓ c d ɗ e f g h i j k ƙ l m n o r s sh t ts u w y z"),
    ("ig", "a b ch d e f g gb gh gw h i ị j k kp kw l m n nw ny ṅ o ọ p r s sh t u ụ v w y z"),
    ("ru", "а б в г д е ё ж з и й к л м н о п р с т у ф х ц ч ш щ ъ ы ь э ю я"),
    ("el", "α β γ δ ε ζ η θ ι κ λ μ ν ξ ο π ρ σ τ υ φ χ ψ ω"),
    ("ar", "ا ب ت ث ج ح خ د ذ ر ز س ش ص ض ط ظ ع غ ف ق ك ل م ن ه و ي"),
)


def _build_offsets() -> tuple[dict[str, int], int]:
    codes = [code for code, _ in BOARDS]
    if len(set(codes)) != len(codes):
        raise ValueError("duplicate board code")
    offsets: dict[str, int] = {}
    pos = 0
    for code, spec in BOARDS:
        letters = spec.split()
        if len(set(letters)) != len(letters):
            raise ValueError(f"board {code} has duplicate letters")
        offsets[code] = pos
        pos += len(letters)
    return offsets, pos


BOARD_OFFSETS, BOARD_LETTERS = _build_offsets()

DIGIT_BASE = BOARD_LETTERS           # digits 0-9 take DIGIT_BASE + d
OTHER_INDEX = BOARD_LETTERS + 10     # symbols and unlisted characters
PLATFORM_COLS = OTHER_INDEX + 1      # base letters, digits and OTHER

EXT_BASE = PLATFORM_COLS             # the extension block starts after OTHER


def _norm(ch: str) -> str:
    return unicodedata.normalize("NFC", ch).lower()


def _build_extension() -> tuple[tuple[str, tuple[str, ...]], ...]:
    face_path = Path(__file__).with_name("face_spec.json")
    face = json.loads(face_path.read_text(encoding="utf-8"))["letters"]
    base = {code: {_norm(t) for t in spec.split()} for code, spec in BOARDS}
    out = []
    for lang in sorted(face):
        want = {_norm(ch) for ch in face[lang]}
        extra = sorted(want - base.get(lang, set()))
        if extra:
            out.append((lang, tuple(extra)))
    return tuple(out)


EXTENSION: tuple[tuple[str, tuple[str, ...]], ...] = _build_extension()


def _build_extension_index() -> dict[str, list[tuple[str, int]]]:
    out: dict[str, list[tuple[str, int]]] = {}
    pos = EXT_BASE
    for code, letters in EXTENSION:
        out.setdefault(code, [])
        for tok in letters:
            out[code].append((tok, pos))
            pos += 1
    return out


EXT_INDEX = _build_extension_index()
EXT_END = EXT_BASE + sum(len(letters) for _, letters in EXTENSION)


def _build_matchers() -> dict[str, list[tuple[str, int]]]:
    out: dict[str, list[tuple[str, int]]] = {}
    for code, spec in BOARDS:
        off = BOARD_OFFSETS[code]
        out[code] = [(tok, off + i) for i, tok in enumerate(spec.split())]
    for code, pairs in EXT_INDEX.items():
        out.setdefault(code, []).extend(pairs)
    return {code: sorted(pairs, key=lambda p: -len(p[0])) for code, pairs in out.items()}


_MATCHERS = _build_matchers()
_LETTERS = {code: tuple(spec.split()) for code, spec in BOARDS}
for _code, _letters in EXTENSION:
    _LETTERS.setdefault(_code, tuple(_letters))


def board_for_language(language: str | None) -> tuple[str, tuple[str, ...]]:
    lang = (language or "en").lower().split("-")[0]
    if lang in _MATCHERS:
        return lang, _LETTERS[lang]
    return "en", _LETTERS["en"]


def letter_chain(text: str, language: str | None) -> list[int]:
    """Global index for each unit of text, read left to right.

    Letters match longest first (so 'ch' beats 'c' on Igbo), across the base board and the
    extension. Digits map to their own index. Everything else maps to OTHER_INDEX.
    The chain is never empty: empty text gives [OTHER_INDEX].
    """
    code, _ = board_for_language(language)
    matchers = _MATCHERS[code]
    s = unicodedata.normalize("NFC", text or "").lower()
    out: list[int] = []
    pos = 0
    while pos < len(s):
        ch = s[pos]
        if ch.isspace():
            pos += 1
            continue
        for tok, idx in matchers:
            if s.startswith(tok, pos):
                out.append(idx)
                pos += len(tok)
                break
        else:
            out.append(DIGIT_BASE + int(ch) if ch in "0123456789" else OTHER_INDEX)
            pos += 1
    return out or [OTHER_INDEX]


def first_letter_index(text: str, language: str | None) -> int:
    """Column identity of the first unit of text (the 'c' in the formula)."""
    return letter_chain(text, language)[0]


def assert_unique_face_ids() -> None:
    """Raise if any letter, digit or extension entry would share an index with another.
    Called by tests and the import check; it never changes placement."""
    seen: dict = {}
    for code, spec_text in BOARDS:
        for i, tok in enumerate(spec_text.split()):
            idx = BOARD_OFFSETS[code] + i
            if idx in seen:
                raise ValueError(f"index {idx} used by {seen[idx]} and {code}:{tok}")
            seen[idx] = f"{code}:{tok}"
    for lang, pairs in EXT_INDEX.items():
        for tok, idx in pairs:
            if idx in seen:
                raise ValueError(f"index {idx} used by {seen[idx]} and {lang}:{tok}")
            seen[idx] = f"{lang}:{tok}"
    for d in range(10):
        idx = DIGIT_BASE + d
        if idx in seen:
            raise ValueError(f"digit {d} index {idx} overlaps {seen[idx]}")
        seen[idx] = f"digit:{d}"

