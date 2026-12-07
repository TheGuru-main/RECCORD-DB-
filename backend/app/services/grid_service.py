"""
Per-tenant object placement on B2 — GSP object Startrow only.

Each tenant instance (org, regular user, or election host) has one grid.
The instance's access rule is chosen at creation and locked after the first write:

  immutable   one entry per name+phone per grid; nothing can be changed.
  append_only entries are never overwritten or deleted; an edit is a new entry
              that links to the original and carries APPEND_MARKER.
  mutable     an entry is overwritten in place; each change is timestamped.

Cells hold a list of entries (oldest first). Signup placement is separate.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Literal

from app.core.gsp import GRID_COLS, GRID_ROWS, place_vote
from app.core.tenant_paths import (
    grid_meta_key,
    host_election_prefix,
    organisation_prefix,
    placement_key,
    regular_prefix,
    replica_key,
)
from app.services.b2_service import b2_service
from app.services.placement_service import (
    place_organisation_object,
    place_regular_object,
)

TenantKind = Literal["regular", "organisation", "host"]
ACCESS_RULES = ("immutable", "append_only", "mutable")
DEFAULT_ACCESS_RULE = "append_only"
APPEND_MARKER = "((_ /text/_))"


class GridRuleError(ValueError):
    """Raised when a write breaks the instance's access rule."""


def _tenant_prefix(kind: TenantKind, tenant_id: str, host_phone: str | None = None) -> str:
    if kind == "regular":
        return regular_prefix(tenant_id)
    if kind == "host":
        if not host_phone:
            raise ValueError("host grid needs the host phone")
        return host_election_prefix(host_phone, tenant_id)
    return organisation_prefix(tenant_id)


def _normalise_cells(cells: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    """Older grids stored one dict per cell. Read them as one-entry lists."""
    out: dict[str, list[dict[str, Any]]] = {}
    for idx, value in cells.items():
        out[idx] = [value] if isinstance(value, dict) else list(value or [])
    return out


def write_object_placement(
    *,
    kind: TenantKind,
    tenant_id: str,
    account_phone_uid: str,
    object_id: str,
    object_name: str,
    description: str | None = None,
    language: str | None = "en",
    access_rule: str | None = None,
    parent_placement_id: str | None = None,
    host_phone: str | None = None,
) -> dict[str, Any]:
    """
    Object placement only.
    account_phone_uid:
      regular -> user phone
      organisation -> organisation phone (never worker personal phone for grid uID)
    access_rule is used only when the instance is created; afterwards the stored rule applies.
    """
    if access_rule is not None and access_rule not in ACCESS_RULES:
        raise GridRuleError(f"unknown access rule: {access_rule}")

    if kind == "host":
        gsp = place_vote(voter_name=object_name, voter_phone=account_phone_uid, language=language)
    elif kind == "regular":
        gsp = place_regular_object(
            user_phone_uid=account_phone_uid,
            object_name=object_name,
            language=language,
        )
    else:
        gsp = place_organisation_object(
            organisation_phone_uid=account_phone_uid,
            object_name=object_name,
            language=language,
        )

    prefix = _tenant_prefix(kind, tenant_id, host_phone)
    now = datetime.now(timezone.utc).isoformat()

    meta = b2_service.get_json(grid_meta_key(prefix))
    if meta is None:
        meta = {
            "tenant_kind": kind,
            "tenant_id": tenant_id,
            "rows": GRID_ROWS,
            "cols": GRID_COLS,
            "placement_version": 3,
            "access_rule": access_rule or DEFAULT_ACCESS_RULE,
            "access_locked": False,
            "keys": {},
            "cells": {},
            "placements": [],
            "updated_at": None,
        }
    if meta.get("cells") and meta.get("placement_version", 2) != 3:
        raise RuntimeError("Grid was placed with placement version 2 (D = 8); run the grid migration before writing.")
    if meta.get("cells") and meta.get("cols") not in (None, GRID_COLS):
        raise RuntimeError(
            "Grid layout changed from the legacy width; run the grid migration before writing objects."
        )
    if meta.get("access_locked") and access_rule is not None and access_rule != meta.get("access_rule"):
        raise GridRuleError(
            f"access rule is locked to '{meta.get('access_rule')}' for this instance"
        )

    rule = meta.get("access_rule", DEFAULT_ACCESS_RULE)
    keys: dict[str, str] = meta.setdefault("keys", {})
    existing_pid = keys.get(gsp.key)

    placement_id = str(object_id)
    revision = 1
    parent = None
    marker = None

    if rule == "immutable":
        if existing_pid:
            raise GridRuleError("immutable: this name and phone are already placed in this grid")
        if parent_placement_id:
            raise GridRuleError("immutable: entries cannot be edited")

    elif rule == "append_only":
        if existing_pid and not parent_placement_id:
            raise GridRuleError("append_only: an edit must link to the current placement")
        if parent_placement_id:
            if parent_placement_id != existing_pid:
                raise GridRuleError("append_only: parent must be the current placement")
            prior = next(
                (e for e in meta.get("placements", []) if e.get("placement_id") == existing_pid),
                None,
            )
            revision = int((prior or {}).get("revision", 1)) + 1
            parent = existing_pid
            marker = APPEND_MARKER

    elif rule == "mutable":
        if existing_pid:
            placement_id = existing_pid
            revision = int(meta.get("revisions", {}).get(existing_pid, 1)) + 1

    record = {
        "placement_id": placement_id,
        "object_id": str(object_id),
        "object_name": object_name,
        "description": description or "",
        "placement_kind": "object",
        "gsp_key": gsp.key,
        "L": gsp.L,
        "S": gsp.S,
        "c": gsp.c,
        "alphabet_len": gsp.alphabet_len,
        "language": gsp.language,
        "start_row": gsp.start_row,
        "start_col": gsp.start_col,
        "cell_index": gsp.cell_index,
        "splits": [{"k": k, "row": row, "col": col} for k, row, col in gsp.splits],
        "account_type": gsp.account_type,
        "account_uid": gsp.account_uid,
        "access_rule": rule,
        "revision": revision,
        "parent_placement_id": parent,
        "marker": marker,
        "created_at": now,
        "updated_at": now,
    }

    b2_service.put_json(placement_key(prefix, placement_id), record)
    for k, row, col in gsp.splits[1:]:
        b2_service.put_json(
            replica_key(prefix, placement_id, k),
            {**record, "replica_k": k, "row": row, "col": col},
        )

    cells = _normalise_cells(meta.get("cells") or {})
    if rule == "mutable" and existing_pid:
        for idx in list(cells):
            kept = [e for e in cells[idx] if e.get("placement_id") != placement_id]
            if kept:
                cells[idx] = kept
            else:
                del cells[idx]

    entry_base = {
        "placement_id": placement_id,
        "object_id": str(object_id),
        "object_name": object_name,
        "description": description or "",
        "revision": revision,
        "parent_placement_id": parent,
        "marker": marker,
        "created_at": now,
        "updated_at": now,
    }
    for k, row, col in gsp.splits:
        idx = str((row - 1) * GRID_COLS + col)
        cells.setdefault(idx, []).append(
            {**entry_base, "replica_k": k, "start_row": row, "start_col": col}
        )
    meta["cells"] = cells

    keys[gsp.key] = placement_id
    meta.setdefault("revisions", {})[placement_id] = revision
    meta["access_locked"] = True
    meta["rows"] = GRID_ROWS
    meta["cols"] = GRID_COLS
    meta["placement_version"] = 3

    entries = [e for e in meta.get("placements", []) if e.get("placement_id") != placement_id]
    entries.insert(0, {
        "placement_id": placement_id,
        "object_id": str(object_id),
        "object_name": object_name,
        "description": description or "",
        "start_row": gsp.start_row,
        "start_col": gsp.start_col,
        "cell_index": gsp.cell_index,
        "revision": revision,
        "parent_placement_id": parent,
        "marker": marker,
        "created_at": now,
    })
    meta["placements"] = entries[:500]
    meta["updated_at"] = now
    b2_service.put_json(grid_meta_key(prefix), meta)
    return record


def get_tenant_grid_meta(*, kind: TenantKind, tenant_id: str) -> dict[str, Any]:
    prefix = _tenant_prefix(kind, tenant_id)
    meta = b2_service.get_json(grid_meta_key(prefix))
    if meta is None:
        return {
            "tenant_kind": kind,
            "tenant_id": tenant_id,
            "rows": GRID_ROWS,
            "cols": GRID_COLS,
            "access_rule": DEFAULT_ACCESS_RULE,
            "access_locked": False,
            "cells": {},
            "placements": [],
            "updated_at": None,
            "storage": "b2" if b2_service.enabled else "disabled",
        }
    meta["rows"] = GRID_ROWS
    meta["cols"] = GRID_COLS
    meta["cells"] = _normalise_cells(meta.get("cells") or {})
    meta["storage"] = "b2" if b2_service.enabled else "disabled"
    return meta


def set_access_rule(*, kind: TenantKind, tenant_id: str, access_rule: str) -> dict[str, Any]:
    """Admin exception to locking: change an instance's access rule and record the change."""
    if access_rule not in ACCESS_RULES:
        raise GridRuleError(f"unknown access rule: {access_rule}")
    prefix = _tenant_prefix(kind, tenant_id)
    now = datetime.now(timezone.utc).isoformat()
    meta = b2_service.get_json(grid_meta_key(prefix))
    if meta is None:
        meta = {
            "tenant_kind": kind,
            "tenant_id": tenant_id,
            "rows": GRID_ROWS,
            "cols": GRID_COLS,
            "placement_version": 3,
            "access_rule": access_rule,
            "access_locked": False,
            "keys": {},
            "cells": {},
            "placements": [],
            "updated_at": None,
        }
        b2_service.put_json(grid_meta_key(prefix), meta)
        return {"access_rule": access_rule, "previous": None}
    previous = meta.get("access_rule", DEFAULT_ACCESS_RULE)
    if previous == access_rule:
        return {"access_rule": access_rule, "previous": previous}
    meta["access_rule"] = access_rule
    meta["access_locked"] = True
    meta.setdefault("rule_changes", []).append({"from": previous, "to": access_rule, "at": now})
    meta["updated_at"] = now
    b2_service.put_json(grid_meta_key(prefix), meta)
    return {"access_rule": access_rule, "previous": previous}
