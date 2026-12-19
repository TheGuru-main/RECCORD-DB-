"""Audit listeners. Every INSERT, UPDATE and DELETE on an audited table writes one hash-chained entry.

The actor is taken from the signed-in token (set by the authentication dependency). Credentials are redacted.
Entries are written after the flush, so generated primary keys are known. The log is append-only in code;
see the database step in the notes for enforcing it at the database level.
"""

from __future__ import annotations

import contextvars
import hashlib
import json
import uuid
from datetime import datetime

from sqlalchemy import event, inspect
from sqlalchemy.orm import Session

from app.models.audit_log import AuditLog

_actor = contextvars.ContextVar("audit_actor", default="system")
SKIP_TABLES = {"audit_logs", "account_sessions", "notifications", "push_subscriptions"}
SENSITIVE = ("password", "hash", "token", "secret", "credential")


def set_actor(claims: dict) -> None:
    _actor.set(f"{claims.get('account_type', '?')}:{claims.get('sub', '?')}")


def _redact(name: str, value):
    if any(s in name.lower() for s in SENSITIVE):
        return "[redacted]"
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, uuid.UUID):
        return str(value)
    return value


def _values(obj, old: bool) -> dict | None:
    state = inspect(obj)
    out = {}
    for attr in state.mapper.column_attrs:
        name = attr.key
        if old:
            hist = state.attrs[name].history
            value = hist.deleted[0] if hist.deleted else getattr(obj, name)
        else:
            value = getattr(obj, name)
        out[name] = _redact(name, value)
    return out


def _key(obj) -> str:
    ident = inspect(obj).identity
    return str(ident[0]) if ident else ""


def _before_flush(session: Session, flush_context, instances) -> None:
    pending = []
    for obj in list(session.new):
        if getattr(obj, "__tablename__", None) in SKIP_TABLES or isinstance(obj, AuditLog):
            continue
        pending.append(("INSERT", obj, None, _values(obj, old=False)))
    for obj in list(session.dirty):
        if getattr(obj, "__tablename__", None) in SKIP_TABLES or isinstance(obj, AuditLog):
            continue
        if session.is_modified(obj, include_collections=False):
            pending.append(("UPDATE", obj, _values(obj, old=True), _values(obj, old=False)))
    for obj in list(session.deleted):
        if getattr(obj, "__tablename__", None) in SKIP_TABLES or isinstance(obj, AuditLog):
            continue
        pending.append(("DELETE", obj, _values(obj, old=True), None))
    session.info["_audit_pending"] = pending


def _after_flush_postexec(session: Session, flush_context) -> None:
    pending = session.info.pop("_audit_pending", [])
    if not pending:
        return
    with session.no_autoflush:
        last = session.query(AuditLog).order_by(AuditLog.seq.desc()).first()
        seq = (last.seq if last else 0)
        prev = (last.hash if last else "0" * 64)
        actor = _actor.get()
        now = datetime.utcnow().isoformat()
        for action, obj, old, new in pending:
            seq += 1
            body = {
                "seq": seq,
                "table": obj.__tablename__,
                "row": _key(obj),
                "action": action,
                "actor": actor,
                "at": now,
                "old": old,
                "new": new,
            }
            canonical = json.dumps(body, sort_keys=True, default=str)
            digest = hashlib.sha256((prev + canonical).encode("utf-8")).hexdigest()
            session.add(AuditLog(
                seq=seq, table_name=obj.__tablename__, row_key=_key(obj), action=action,
                actor=actor, old_value=json.dumps(old, default=str, sort_keys=True) if old else None,
                new_value=json.dumps(new, default=str, sort_keys=True) if new else None,
                prev_hash=prev, hash=digest,
            ))
            prev = digest


def verify_chain(session: Session) -> dict:
    """Recompute every hash. Returns the first broken sequence number, or None if the chain is intact."""
    prev = "0" * 64
    for row in session.query(AuditLog).order_by(AuditLog.seq.asc()).all():
        body = {
            "seq": row.seq, "table": row.table_name, "row": row.row_key, "action": row.action,
            "actor": row.actor, "at": row.at.replace(tzinfo=None).isoformat() if row.at else None,
            "old": json.loads(row.old_value) if row.old_value else None,
            "new": json.loads(row.new_value) if row.new_value else None,
        }
        expected = hashlib.sha256((prev + json.dumps(body, sort_keys=True, default=str)).encode("utf-8")).hexdigest()
        if row.prev_hash != prev or row.hash != expected:
            return {"intact": False, "broken_at": row.seq}
        prev = row.hash
    return {"intact": True, "broken_at": None}


event.listen(Session, "before_flush", _before_flush)
event.listen(Session, "after_flush_postexec", _after_flush_postexec)
