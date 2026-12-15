"""Tools an admin can switch on per worker. Keys are stable; labels are for the screen."""

from __future__ import annotations

TOOLS: tuple[tuple[str, str, bool], ...] = (
    ("commit", "Commit records", True),
    ("checkout", "Checkout calculator", False),
    ("media_upload", "Media upload and file opening", False),
    ("wordbud", "Wordbud", False),
    ("export_print", "Print and export summaries", False),
    ("polls_surveys", "Polls and surveys", False),
    ("lookup_org", "Lookup across the whole organisation", False),
    ("notifications", "Send notifications to others", False),
)
TOOL_KEYS = tuple(key for key, _, _ in TOOLS)
DEFAULT_ON = frozenset(key for key, _, on in TOOLS if on)


def validate_tool(key: str) -> str:
    if key not in TOOL_KEYS:
        raise ValueError(f"unknown tool: {key}")
    return key
