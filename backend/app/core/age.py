"""Age rules.

Regular signup: 16 minimum, checked on the day of signup, from the date of birth declared.
Consent: a minor needs a guardian to confirm the account. The age depends on the context:
  institution  under 17
  government   under 18
  regular      under 18 (default; set here)

Voting: the minimum depends on the election type (18 for government, 16 for school),
checked on the election start date, from the date of birth the voter declared.
"""

from __future__ import annotations

from datetime import date

REGULAR_SIGNUP_MIN_AGE = 16
SCHOOL_ELECTION_MIN_AGE = 16
GOVERNMENT_ELECTION_MIN_AGE = 18

CONSENT_AGE = {"institution": 17, "government": 18, "regular": 18}


def years_on(date_of_birth: date, on: date) -> int:
    """Whole years of age on a given day."""
    return on.year - date_of_birth.year - (1 if (on.month, on.day) < (date_of_birth.month, date_of_birth.day) else 0)


def consent_age(context: str | None) -> int:
    return CONSENT_AGE.get((context or "regular").strip().lower(), CONSENT_AGE["regular"])


def consent_required(date_of_birth: date, on: date, context: str | None = "regular") -> bool:
    return years_on(date_of_birth, on) < consent_age(context)


def election_min_age(election_type: str | None) -> int:
    if (election_type or "").strip().lower() == "school":
        return SCHOOL_ELECTION_MIN_AGE
    return GOVERNMENT_ELECTION_MIN_AGE
