"""Labeller storage on B2, keyed by the organisation's or user's phone UID. Append-only: each row is its own object.

Layout: labeller/<uid>/tasks/<task_id>.json and labeller/<uid>/labels/<label_id>.json. Rows are never rewritten.
"""

from __future__ import annotations


def _base(uid: str) -> str:
    return f"labeller/{uid}"


def save_task(b2, uid: str, task: dict) -> bool:
    return bool(b2.put_json(f"{_base(uid)}/tasks/{task['id']}.json", task))


def save_label(b2, uid: str, label: dict) -> bool:
    return bool(b2.put_json(f"{_base(uid)}/labels/{label['id']}.json", label))


def load_labels(b2, uid: str, label_ids: list) -> list:
    out = []
    for lid in label_ids:
        row = b2.get_json(f"{_base(uid)}/labels/{lid}.json")
        if row:
            out.append(row)
    return out
