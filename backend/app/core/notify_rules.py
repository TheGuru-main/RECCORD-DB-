"""Notification wording. Pure rules: templates per kind, safe placeholders, optional overrides."""

from __future__ import annotations

TEMPLATES: dict[str, tuple[str, str]] = {
    "commit": ("New record from {who}", "{who} added {name} to the organisation grid."),
    "form_response": ("New response", "{who} answered \"{title}\"."),
    "message": ("New message from a voter", "{who}: {text}"),
}
KINDS = tuple(TEMPLATES)
FIELD_MAX = 200


class _Safe(dict):
    def __missing__(self, key):
        return ""


def _clean(value) -> str:
    return " ".join(str(value or "").split())[:FIELD_MAX]


def render(kind: str, params: dict | None, overrides: dict | None = None) -> tuple[str, str]:
    if kind not in TEMPLATES:
        raise ValueError(f"unknown notification kind: {kind}")
    title_t, body_t = (overrides or {}).get(kind) or TEMPLATES[kind]
    values = _Safe({k: _clean(v) for k, v in (params or {}).items()})
    return title_t.format_map(values), body_t.format_map(values)
