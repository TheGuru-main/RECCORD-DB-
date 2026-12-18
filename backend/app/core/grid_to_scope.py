"""Grid views by account type. A view is a display split of the one logical grid.

Placement and lookup never depend on the view. The view tags a commit and sets how it is shown.
Lookup always reads the whole grid, so there is no cross-view split search.
"""

from __future__ import annotations

VIEWS: dict[str, tuple] = {
    "full": (None, None, "Full grid"),
    "diary": (5, 12, "Diary"),
    "journal": (20, 30, "Journal"),
    "org_core": (30, 30, "Organisation core"),
    "org_registry": (45, 64, "Organisation register"),
}

ALLOWED: dict[str, tuple] = {
    "regular": ("full", "diary", "journal"),
    "organisation": ("full", "org_core", "org_registry"),
    "worker": ("full", "org_core", "org_registry"),
}

DEFAULT: dict[str, str] = {
    "regular": "diary",
    "organisation": "org_core",
    "worker": "org_core",
}


def allowed_views(account_type: str) -> tuple:
    return ALLOWED.get(account_type, ("full",))


def face_for(key: str):
    cols, rows, _ = VIEWS[key]
    return None if cols is None else (cols, rows)


def label_for(key: str) -> str:
    cols, rows, name = VIEWS[key]
    return name if cols is None else f"{name} \u00b7 {cols} \u00d7 {rows}"


def validate_target(account_type: str, target: str | None) -> str:
    key = target or DEFAULT.get(account_type, "full")
    if key not in VIEWS:
        raise ValueError(f"unknown grid view: {key}")
    if key not in allowed_views(account_type):
        raise ValueError(f"grid view {key} is not available to this account")
    return key


def views_for(account_type: str) -> list:
    return [{"key": k, "label": label_for(k), "face": (list(face_for(k)) if face_for(k) else None)}
            for k in allowed_views(account_type)]
