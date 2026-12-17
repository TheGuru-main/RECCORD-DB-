"""Language boards for the platform grid.

Each board lists its base letters in alphabetical order, separated by spaces. A letter can be a
digraph (ch, gb, sh, ts, ...) and counts as one letter.

Indices: base letters take their board offset plus their position. Digits take DIGIT_BASE + d.
OTHER_INDEX takes symbols and unlisted characters. The EXTENSION block takes the accented and
loan letters the face carries but the base boards lack. Extension indices start after OTHER, so
no existing index moves. Index numbers only identify a letter; they need not match any other grid.
No folding: letters match exactly after NFC normalisation and lowercasing.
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

EXTENSION: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("fr", ("à", "â", "ä", "æ", "ç", "è", "é", "ê", "ë", "î", "ï", "ô", "ù", "û", "ü", "ÿ", "œ")),
    ("es", ("á", "é", "í", "ó", "ú", "ü")),
    ("pt", ("à", "á", "â", "ã", "ç", "é", "ê", "í", "ó", "ô", "õ", "ú")),
    ("it", ("à", "è", "é", "ì", "í", "î", "ò", "ó", "ù", "ú")),
    ("sw", ("c", "q", "x")),
    ("yo", ("c", "q", "v", "x", "z", "à", "á", "è", "é", "ì", "í", "ò", "ó", "ù", "ú", "ń")),
    ("ha", ("p", "q", "v", "x", "ƴ")),
    ("ig", ("c", "q", "x", "ñ")),
    ("ar", ("ء", "آ", "أ", "ؤ", "إ", "ئ", "ة", "ى")),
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


def _build_extension() -> dict[str, list[tuple[str, int]]]:
    out: dict[str, list[tuple[str, int]]] = {}
    pos = EXT_BASE
    for code, letters in EXTENSION:
        if len(set(letters)) != len(letters):
            raise ValueError(f"extension for {code} has duplicate letters")
        out.setdefault(code, [])
        for tok in letters:
            out[code].append((tok, pos))
            pos += 1
    return out


EXT_INDEX = _build_extension()
EXT_END = EXT_BASE + sum(len(letters) for _, letters in EXTENSION)

_LETTERS = {code: tuple(spec.split()) for code, spec in BOARDS}


def _build_matchers() -> dict[str, list[tuple[str, int]]]:
    out: dict[str, list[tuple[str, int]]] = {}
    for code, spec in BOARDS:
        off = BOARD_OFFSETS[code]
        out[code] = [(tok, off + i) for i, tok in enumerate(spec.split())]
    for code, pairs in EXT_INDEX.items():
        out.setdefault(code, []).extend(pairs)
    return {code: sorted(pairs, key=lambda p: -len(p[0])) for code, pairs in out.items()}


_MATCHERS = _build_matchers()


def board_for_language(language: str | None) -> tuple[str, tuple[str, ...]]:
    lang = (language or "en").lower().split("-")[0]
    if lang in _LETTERS:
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
