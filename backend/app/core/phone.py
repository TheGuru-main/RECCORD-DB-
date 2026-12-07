"""One canonical phone form for comparisons and registry keys: '+' then digits."""

import re


def canonical_phone(value: object) -> str:
    digits = re.sub(r"\D", "", str(value or ""))
    return f"+{digits}" if digits else ""
