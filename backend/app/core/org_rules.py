"""Organisation types and department names. Pure rules, no database."""

from __future__ import annotations

ORG_TYPES = ("school", "records", "association", "merchant", "eatery", "filling_station", "hotel", "other")
DEPARTMENT_NAME_MAX = 64


def validate_org_type(value: str | None) -> str:
    if value not in ORG_TYPES:
        raise ValueError("organisation type is required and must be one of: " + ", ".join(ORG_TYPES))
    return value


def normalise_department(name: str | None) -> str:
    cleaned = " ".join(str(name or "").split())
    if not cleaned:
        raise ValueError("department name must not be empty")
    if len(cleaned) > DEPARTMENT_NAME_MAX:
        raise ValueError(f"department name must be at most {DEPARTMENT_NAME_MAX} characters")
    return cleaned
