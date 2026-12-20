"""Grid write rules for immutable, append-only, and mutable instances.

Pure logic: no database or storage. The grid service loads the current state
under a row lock, asks this module what the write means, then applies it.
"""

from __future__ import annotations

from typing import Any

ACCESS_RULES = ("immutable", "append_only", "mutable")
DEFAULT_ACCESS_RULE = "append_only"
APPEND_MARKER = "((_ /text/_))"


class GridRuleError(ValueError):
    """Raised when a write breaks the instance's access rule."""


def decide_write(
    rule: str,
    existing_pid: str | None,
    parent_placement_id: str | None,
    object_id: object,
    prior_revision: int,
) -> dict[str, Any]:
    """Return placement_id, revision, parent and marker for a write, or raise GridRuleError."""
    new_id = str(object_id)

    if rule == "immutable":
        if existing_pid:
            raise GridRuleError("immutable: this name and phone are already placed in this grid")
        if parent_placement_id:
            raise GridRuleError("immutable: entries cannot be edited")
        return {"placement_id": new_id, "revision": 1, "parent": None, "marker": None}

    if rule in ("append_only", "mutable"):
        if parent_placement_id and existing_pid and parent_placement_id != existing_pid:
            raise GridRuleError("append: parent must be the current placement")
        if existing_pid:
            return {
                "placement_id": new_id,
                "revision": prior_revision + 1,
                "parent": parent_placement_id,
                "marker": APPEND_MARKER,
            }
        return {"placement_id": new_id, "revision": 1, "parent": None, "marker": None}

    raise GridRuleError(f"unknown access rule: {rule}")


NAME_MAX = 255
DESCRIPTION_MAX = 60000  # stored HTML; the editor enforces 6000 words


def validate_entry(object_name: str | None, description: str | None) -> None:
    """Reject names and descriptions the grid cannot store. Raises GridRuleError."""
    name = (object_name or "").strip()
    if not name:
        raise GridRuleError("name must not be empty")
    if len(name) > NAME_MAX:
        raise GridRuleError(f"name must be at most {NAME_MAX} characters")
    if description is not None and len(description) > DESCRIPTION_MAX:
        raise GridRuleError(f"description must be at most {DESCRIPTION_MAX} characters")
