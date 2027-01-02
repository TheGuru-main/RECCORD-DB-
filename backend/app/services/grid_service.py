"""Per-tenant object placement.

Grid state (instance rules, cells, latest-per-key) lives in PostgreSQL. Each write
locks the instance row (SELECT ... FOR UPDATE), so concurrent writes serialise and
no write can overwrite another. B2 keeps the replica blobs.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Literal

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.core.scripts import detect_language
from app.core.database import SessionLocal
from app.core.gsp import GRID_COLS, GRID_ROWS, place_vote
from app.core.grid_rules import (
    ACCESS_RULES,
    APPEND_MARKER,
    DEFAULT_ACCESS_RULE,
    GridRuleError,
    decide_write,
    validate_entry,
)
from app.core.tenant_paths import (
    host_election_prefix,
    organisation_prefix,
    placement_key,
    regular_prefix,
    replica_key,
)
from app.models.grid import GridEntry, GridInstance, GridKey
from app.services.b2_service import b2_service
from app.services.placement_service import (
    place_organisation_object,
    place_regular_object,
)

TenantKind = Literal["regular", "organisation", "host"]

MAX_META_ENTRIES = 5000

__all__ = [
    "ACCESS_RULES", "APPEND_MARKER", "DEFAULT_ACCESS_RULE", "GridRuleError",
    "write_object_placement", "get_tenant_grid_meta", "set_access_rule",
]


def _tenant_prefix(kind: TenantKind, tenant_id: str, host_phone: str | None = None) -> str:
    if kind == "regular":
        return regular_prefix(tenant_id)
    if kind == "host":
        if not host_phone:
            raise ValueError("host grid needs the host phone")
        return host_election_prefix(host_phone, tenant_id)
    return organisation_prefix(tenant_id)


def _open(session: Session | None) -> tuple[Session, bool]:
    if session is not None:
        return session, False
    return SessionLocal(), True


def _ensure_instance(db: Session, *, kind: str, tenant_id: str, prefix: str, rule: str | None) -> GridInstance:
    db.execute(
        pg_insert(GridInstance)
        .values(
            tenant_key=prefix,
            kind=kind,
            tenant_id=str(tenant_id),
            rows=GRID_ROWS,
            cols=GRID_COLS,
            placement_version=3,  # legacy column, fixed; dropped with Alembic
            access_rule=rule or DEFAULT_ACCESS_RULE,
            access_locked=False,
            rule_changes=[],
        )
        .on_conflict_do_nothing(index_elements=["tenant_key"])
    )
    inst = db.execute(
        select(GridInstance).where(GridInstance.tenant_key == prefix).with_for_update()
    ).scalar_one()
    if inst.cols != GRID_COLS:
        raise RuntimeError("Grid was placed with an older layout; run the grid migration before writing.")
    return inst


def _entry_dict(e: GridEntry) -> dict[str, Any]:
    return {
        "placement_id": e.placement_id,
        "object_id": e.object_id,
        "object_name": e.object_name,
        "description": e.description,
        "replica_k": e.replica_k,
        "start_row": e.start_row,
        "start_col": e.start_col,
        "revision": e.revision,
        "parent_placement_id": e.parent_placement_id,
        "marker": e.marker,
        "access_rule": e.access_rule,
        "author_name": e.author_name,
        "author_role": e.author_role,
        "author_department": e.author_department,
        "created_at": e.created_at.isoformat() if e.created_at else None,
    }


def write_object_placement(
    *,
    kind: TenantKind,
    tenant_id: str,
    account_phone_uid: str,
    object_id: str,
    object_name: str,
    description: str | None = None,
    language: str | None = None,
    access_rule: str | None = None,
    parent_placement_id: str | None = None,
    host_phone: str | None = None,
    session: Session | None = None,
    author: dict | None = None,
    change: str = "new",
    when_text: str | None = None,
) -> dict[str, Any]:
    """Place an object (or a vote's roll status) on the tenant grid.

    With no session, the write commits on its own. With a session, the caller
    commits or rolls back with the rest of its transaction.
    """
    if access_rule is not None and access_rule not in ACCESS_RULES:
        raise GridRuleError(f"unknown access rule: {access_rule}")
    validate_entry(object_name, description)

    if kind == "host":
        gsp = place_vote(voter_name=object_name, voter_phone=account_phone_uid, language=language or detect_language(object_name))
    elif kind == "regular":
        gsp = place_regular_object(user_phone_uid=account_phone_uid, object_name=object_name, language=language or detect_language(object_name))
    else:
        gsp = place_organisation_object(organisation_phone_uid=account_phone_uid, object_name=object_name, language=language or detect_language(object_name))

    prefix = _tenant_prefix(kind, tenant_id, host_phone)
    db, own = _open(session)
    try:
        inst = _ensure_instance(db, kind=kind, tenant_id=tenant_id, prefix=prefix, rule=access_rule)
        if inst.access_locked and access_rule is not None and access_rule != inst.access_rule:
            raise GridRuleError(f"access rule is locked to '{inst.access_rule}' for this instance")

        rule_for_write = inst.access_rule
        if parent_placement_id:
            from sqlalchemy import select as _select
            parent_rule = db.scalar(
                _select(GridEntry.access_rule).where(GridEntry.placement_id == str(parent_placement_id))
                .order_by(GridEntry.revision.desc()).limit(1)
            )
            if parent_rule is not None:
                rule_for_write = parent_rule

        key_row = db.get(GridKey, (inst.id, gsp.key))
        existing_pid = key_row.placement_id if key_row else None
        prior_revision = key_row.revision if key_row else 1

        decision = decide_write(rule_for_write, existing_pid, parent_placement_id, object_id, prior_revision,
                                change=change, when_text=when_text)
        placement_id = decision["placement_id"]
        revision = decision["revision"]
        parent = decision["parent"]
        marker = decision["marker"]
        now = datetime.now(timezone.utc)

        for k, row, col in gsp.splits:
            db.add(GridEntry(
                instance_id=inst.id,
                cell_index=(row - 1) * GRID_COLS + col,
                replica_k=k,
                placement_id=placement_id,
                object_id=str(object_id),
                object_name=object_name,
                description=description or "",
                revision=revision,
                parent_placement_id=parent,
                marker=marker,
                start_row=row,
                start_col=col,
                created_at=now,
                access_rule=rule_for_write,
                author_name=(author or {}).get("author_name"),
                author_role=(author or {}).get("author_role"),
                author_department=(author or {}).get("author_department"),
            ))

        if key_row is None:
            db.add(GridKey(instance_id=inst.id, gsp_key=gsp.key, placement_id=placement_id, revision=revision))
        else:
            key_row.placement_id = placement_id
            key_row.revision = revision

        inst.access_locked = True
        inst.updated_at = now
        if own:
            db.commit()
    except Exception:
        if own:
            db.rollback()
        raise
    finally:
        if own:
            db.close()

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
        "access_rule": inst.access_rule,
        "revision": revision,
        "parent_placement_id": parent,
        "marker": marker,
        "created_at": now.isoformat(),
        "updated_at": now.isoformat(),
    }
    try:
        b2_service.put_json(placement_key(prefix, placement_id), record)
        for k, row, col in gsp.splits[1:]:
            b2_service.put_json(
                replica_key(prefix, placement_id, k),
                {**record, "replica_k": k, "row": row, "col": col},
            )
    except Exception:
        pass  # B2 blobs are a copy; the database holds the authoritative state
    return record


def get_tenant_grid_meta(*, kind: TenantKind, tenant_id: str, visible: set[str] | None = None,
                         session: Session | None = None) -> dict[str, Any]:
    prefix = _tenant_prefix(kind, tenant_id)
    db, own = _open(session)
    try:
        inst = db.execute(select(GridInstance).where(GridInstance.tenant_key == prefix)).scalar_one_or_none()
        if inst is None:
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
                "storage": "database",
            }
        stmt = select(GridEntry).where(GridEntry.instance_id == inst.id)
        if visible is not None:
            if visible:
                stmt = stmt.where(GridEntry.placement_id.in_(sorted(visible)))
            else:
                stmt = stmt.where(GridEntry.id.is_(None))
        newest = db.execute(
            stmt.order_by(GridEntry.created_at.desc()).limit(MAX_META_ENTRIES + 1)
        ).scalars().all()
        truncated = len(newest) > MAX_META_ENTRIES
        entries = list(reversed(newest[:MAX_META_ENTRIES]))
        cells: dict[str, list[dict[str, Any]]] = {}
        for e in entries:
            cells.setdefault(str(e.cell_index), []).append(_entry_dict(e))
        placements = [_entry_dict(e) for e in reversed(entries) if e.replica_k == 0][:500]
        return {
            "tenant_kind": kind,
            "tenant_id": tenant_id,
            "rows": inst.rows,
            "cols": inst.cols,
            "access_rule": inst.access_rule,
            "access_locked": inst.access_locked,
            "rule_changes": inst.rule_changes,
            "cells": cells,
            "placements": placements,
            "updated_at": inst.updated_at.isoformat() if inst.updated_at else None,
            "storage": "database",
            "truncated": truncated,
            "scope": "school" if visible is None else "assigned",
        }
    finally:
        if own:
            db.close()


def set_access_rule(*, kind: TenantKind, tenant_id: str, access_rule: str, session: Session | None = None) -> dict[str, Any]:
    """Set an instance's rule. Before the first write it is a creation-time choice.
    After the first write it is the admin exception to locking, and each change is recorded."""
    if access_rule not in ACCESS_RULES:
        raise GridRuleError(f"unknown access rule: {access_rule}")
    prefix = _tenant_prefix(kind, tenant_id)
    db, own = _open(session)
    try:
        inst = _ensure_instance(db, kind=kind, tenant_id=tenant_id, prefix=prefix, rule=access_rule)
        previous = inst.access_rule
        if previous == access_rule:
            if own:
                db.commit()
            return {"access_rule": access_rule, "previous": previous}
        now = datetime.now(timezone.utc)
        if inst.access_locked:
            inst.rule_changes = list(inst.rule_changes or []) + [
                {"from": previous, "to": access_rule, "at": now.isoformat()}
            ]
        inst.access_rule = access_rule
        inst.updated_at = now
        if own:
            db.commit()
        return {"access_rule": access_rule, "previous": previous}
    except Exception:
        if own:
            db.rollback()
        raise
    finally:
        if own:
            db.close()


def _visible_filter(stmt, visible):
    if visible is None:
        return stmt
    if not visible:
        return stmt.where(GridEntry.id.is_(None))
    return stmt.where(GridEntry.placement_id.in_(sorted(visible)))


def get_grid_summary(*, kind: TenantKind, tenant_id: str, visible: set[str] | None = None) -> dict[str, Any]:
    """Cell bitmask per occupied cell, for the canvas. Only cells with visible entries are included."""
    from sqlalchemy import func, literal
    db, own = _open(None)
    try:
        prefix = _tenant_prefix(kind, tenant_id)
        inst = db.execute(select(GridInstance).where(GridInstance.tenant_key == prefix)).scalar_one_or_none()
        out: dict[str, Any] = {
            "tenant_kind": kind,
            "tenant_id": tenant_id,
            "rows": GRID_ROWS,
            "cols": GRID_COLS,
            "access_rule": DEFAULT_ACCESS_RULE,
            "access_locked": False,
            "scope": "school" if visible is None else "assigned",
            "cells": {},
            "storage": "database",
        }
        if inst is None:
            return out
        out.update({"rows": inst.rows, "cols": inst.cols, "access_rule": inst.access_rule,
                    "access_locked": inst.access_locked})
        bit = literal(1).op("<<")(GridEntry.replica_k)
        stmt = select(GridEntry.cell_index, func.bit_or(bit)).where(GridEntry.instance_id == inst.id)
        stmt = _visible_filter(stmt, visible).group_by(GridEntry.cell_index)
        out["cells"] = {str(ci): int(bits) for ci, bits in db.execute(stmt).all()}
        return out
    finally:
        if own:
            db.close()


def get_grid_cells(*, kind: TenantKind, tenant_id: str, idxs: list[int],
                   visible: set[str] | None = None) -> dict[str, Any]:
    """Entries for the requested cells that this account may see. Cells holding only out-of-scope entries are listed in 'na'."""
    db, own = _open(None)
    try:
        prefix = _tenant_prefix(kind, tenant_id)
        inst = db.execute(select(GridInstance).where(GridInstance.tenant_key == prefix)).scalar_one_or_none()
        cells: dict[str, list[dict[str, Any]]] = {}
        hidden: set[int] = set()
        if inst is not None:
            rows = db.scalars(
                select(GridEntry).where(GridEntry.instance_id == inst.id, GridEntry.cell_index.in_(idxs))
                .order_by(GridEntry.created_at.asc())
            ).all()
            for e in rows:
                if visible is not None and e.placement_id not in visible:
                    hidden.add(e.cell_index)
                    continue
                cells.setdefault(str(e.cell_index), []).append(_entry_dict(e))
        na = sorted(ci for ci in hidden if str(ci) not in cells)
        return {"cells": cells, "na": na}
    finally:
        if own:
            db.close()
