"""Language boards for the platform grid (15 languages).

Each board lists its letters in alphabetical order, separated by spaces.
A letter can be a digraph (ch, gb, sh, ts, ...) and counts as one letter.
A letter's column is its global index: the board's offset plus its position
in the board. No folding: letters match exactly after NFC normalisation and
lowercasing. Anything not on a board (digits, symbols, unlisted letters)
goes to OTHER_INDEX.

Sources: standard orthographies for each language (Ọnwụ orthography for Igbo,
Boko for Hausa, the standard Yoruba alphabet, and so on). Board contents
still need your review before they are final.
"""

from __future__ import annotations

import unicodedata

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

DIGIT_BASE = BOARD_LETTERS           # digits 0-9 take BOARD_LETTERS + d
OTHER_INDEX = BOARD_LETTERS + 10     # symbols and unlisted letters
PLATFORM_COLS = OTHER_INDEX + 1      # every letter, 10 digits, and OTHER

_LETTERS = {code: tuple(spec.split()) for code, spec in BOARDS}


def board_for_language(language: str | None) -> tuple[str, tuple[str, ...]]:
    lang = (language or "en").lower().split("-")[0]
    if lang in _LETTERS:
        return lang, _LETTERS[lang]
    return "en", _LETTERS["en"]


def letter_chain(text: str, language: str | None) -> list[int]:
    """Global index for each unit of text, read left to right.

    Board letters match longest first (so 'ch' beats 'c' on Igbo). Digits map
    to their own index. Everything else maps to OTHER_INDEX. The chain is never
    empty: empty text gives [OTHER_INDEX].
    """
    code, letters = board_for_language(language)
    offset = BOARD_OFFSETS[code]
    s = unicodedata.normalize("NFC", text or "").lower()
    ordered = sorted(
        ((len(tok), idx, tok) for idx, tok in enumerate(letters)),
        reverse=True,
    )
    out: list[int] = []
    pos = 0
    while pos < len(s):
        ch = s[pos]
        if ch.isspace():
            pos += 1
            continue
        for _, idx, tok in ordered:
            if s.startswith(tok, pos):
                out.append(offset + idx)
                pos += len(tok)
                break
        else:
            out.append(DIGIT_BASE + int(ch) if ch in "0123456789" else OTHER_INDEX)
            pos += 1
    return out or [OTHER_INDEX]


def first_letter_index(text: str, language: str | None) -> int:
    """Column identity of the first unit of text (the 'c' in the formula)."""
    return letter_chain(text, language)[0]
