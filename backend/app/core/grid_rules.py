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


def revision_marker(change: str, when_text: str) -> str:
    """The marker on a revision: the append marker or 'edited', with the date and time (UTC)."""
    if change == "edit":
        return f"edited {when_text}"
    return f"{APPEND_MARKER} {when_text}"


def decide_write(
    rule: str,
    existing_pid: str | None,
    parent_placement_id: str | None,
    object_id: object,
    prior_revision: int,
    change: str = "new",
    when_text: str | None = None,
) -> dict[str, Any]:
    """Return placement_id, revision, parent and marker for a write, or raise GridRuleError.

    change "new": a new card. Same-name cards are separate cards.
    change "append": an addition to the current record. Same placement, marked.
    change "edit": the record's text changed in place. Same placement, marked edited. Mutable only.
    """
    new_id = str(object_id)
    if change not in ("new", "append", "edit"):
        raise GridRuleError(f"unknown change: {change}")

    if rule == "immutable":
        if parent_placement_id or change != "new":
            raise GridRuleError("immutable: entries cannot be edited or added to")
        return {"placement_id": new_id, "revision": 1, "parent": None, "marker": None}

    if rule not in ("append_only", "mutable"):
        raise GridRuleError(f"unknown access rule: {rule}")

    if change == "edit" and rule != "mutable":
        raise GridRuleError("append only: existing text cannot be changed, only added to")

    if change in ("append", "edit"):
        if not existing_pid or parent_placement_id != existing_pid:
            raise GridRuleError("this is not the current version of the record; open the latest version")
        return {
            "placement_id": existing_pid,
            "revision": prior_revision + 1,
            "parent": None,
            "marker": revision_marker(change, when_text or ""),
        }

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
