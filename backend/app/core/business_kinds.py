"""Business kinds and education levels: one catalogue for organisations and regular users.

Pure rules, no database. The sign-up pages load the catalogue from GET /auth/business-kinds,
so there is one source. Education is an organisation kind only.
"""

from __future__ import annotations

ORG_KINDS = (
    ("education", "Education (school or institution)", "education"),
    ("hotel", "Hotel", "hospitality"),
    ("guest_house", "Guest house or lodge", "hospitality"),
    ("restaurant", "Restaurant or eatery", "hospitality"),
    ("event_venue", "Event venue", "hospitality"),
    ("catering", "Catering company", "hospitality"),
    ("supermarket", "Supermarket", "retail"),
    ("multi_branch_retail", "Multi-branch retailer", "retail"),
    ("merchant_shop", "Shop or merchant", "retail"),
    ("pharmacy", "Pharmacy", "retail"),
    ("wholesale", "Wholesale distributor", "retail"),
    ("filling_station", "Filling station", "retail"),
    ("association", "Association or cooperative", "other"),
    ("records_office", "Records office", "other"),
    ("other", "Other", "other"),
)

REGULAR_KINDS = (
    ("personal", "Personal records", "personal"),
    ("hotel_owner", "Hotel owner", "hospitality"),
    ("guest_house_owner", "Guest house owner", "hospitality"),
    ("restaurant_owner", "Restaurant owner", "hospitality"),
    ("caterer", "Caterer", "hospitality"),
    ("shop_owner", "Shop owner", "retail"),
    ("market_trader", "Market trader", "retail"),
    ("supplier", "Supplier", "retail"),
    ("pharmacy_owner", "Pharmacy owner", "retail"),
    ("wholesale_trader", "Wholesale trader", "retail"),
    ("freelancer", "Freelancer", "other"),
    ("landlord", "Landlord", "other"),
    ("transport_operator", "Transport operator", "other"),
    ("artisan", "Artisan or tradesperson", "other"),
    ("other", "Other", "other"),
)

EDUCATION_LEVELS = (
    ("nursery", "Nursery", "state_ministry"),
    ("primary", "Primary school", "state_ministry"),
    ("secondary", "Secondary school", "state_ministry"),
    ("primary_and_secondary", "Primary and secondary school together", "state_ministry"),
    ("polytechnic", "Polytechnic", "NBTE"),
    ("monotechnic", "Monotechnic", "NBTE"),
    ("college_of_agriculture", "College of agriculture", "NBTE"),
    ("technical_college", "Technical college", "NBTE"),
    ("institute_of_technology", "Institute of technology", "NBTE"),
    ("college_of_education", "College of education", "NCCE"),
    ("university", "University", "NUC"),
)

REGULATOR_LABELS = {
    "state_ministry": "State ministry",
    "NBTE": "NBTE",
    "NCCE": "NCCE",
    "NUC": "NUC",
}

COMBINED = "primary_and_secondary"
SEPARATE = frozenset({"primary", "secondary"})
REFERENCE_MAX = 64


def validate_business_kind(scope: str, value: str | None) -> str | None:
    codes = {code for code, _label, _group in (ORG_KINDS if scope == "organisation" else REGULAR_KINDS)}
    if not value:
        if scope == "organisation":
            raise ValueError("business type is required")
        return None
    if value not in codes:
        raise ValueError("business type is not in the list for this account")
    return value


def validate_levels(kind: str | None, levels: list | None) -> list[dict]:
    """Return the level rows to store. Only education takes levels."""
    if kind != "education":
        return []
    picks = list(levels or [])
    if not picks:
        raise ValueError("choose at least one education level")
    labels = {code: label for code, label, _reg in EDUCATION_LEVELS}
    regulators = {code: reg for code, _label, reg in EDUCATION_LEVELS}
    codes = [str(p.get("level", "")).strip() for p in picks]
    for code in codes:
        if code not in regulators:
            raise ValueError(f"unknown education level: {code}")
    if len(set(codes)) != len(codes):
        raise ValueError("each education level can be chosen once")
    if COMBINED in codes and SEPARATE & set(codes):
        raise ValueError("choose Primary and secondary together, or the two separately, not both")
    rows = []
    for p in picks:
        code = str(p.get("level", "")).strip()
        ref = " ".join(str(p.get("reference") or "").split())
        if not ref:
            raise ValueError(f"enter the reference number for {labels[code]}")
        if len(ref) > REFERENCE_MAX:
            raise ValueError(f"reference must be at most {REFERENCE_MAX} characters")
        rows.append({"level": code, "regulator": regulators[code], "reference": ref})
    return rows


def catalogue() -> dict:
    return {
        "organisation": [{"code": c, "label": l, "group": g} for c, l, g in ORG_KINDS],
        "regular": [{"code": c, "label": l, "group": g} for c, l, g in REGULAR_KINDS],
        "education_levels": [
            {"code": c, "label": l, "regulator": r, "regulator_label": REGULATOR_LABELS[r]}
            for c, l, r in EDUCATION_LEVELS
        ],
        "combined_rule": "Primary and secondary together cannot be combined with Primary or Secondary on their own.",
    }
