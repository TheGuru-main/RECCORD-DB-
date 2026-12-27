"""One canonical phone form for comparisons and registry keys: '+' then digits."""

import re


def canonical_phone(value: object) -> str:
    digits = re.sub(r"\D", "", str(value or ""))
    return f"+{digits}" if digits else ""


def international_phone(value: object, default_cc: str = "234") -> str:
    """Matching form of a phone: international with '+'. A national number (leading 0) takes the default
    calling code (234 for Nigeria). Used for recognition only; the stored uID keeps its international form
    (docs/API-CONTRACT.md, section 6)."""
    digits = re.sub(r"\D", "", str(value or ""))
    if not digits:
        return ""
    if digits.startswith("0"):
        digits = default_cc + digits[1:]
    return f"+{digits}"
