"""Labeller core: write-once label rows, tasks from OCR results, and the agreement export. Pure logic.

A label row is never edited: a correction is a new row that supersedes it, and both remain.
Task kinds come from the OCR job: character, line, angle, pixel_shape.
The agreement export gives (labeller, type) pairs per task, for the chi-square test. The test runs only when
every labeller in the export has at least MIN_LABELS labels; below that the export says so and makes no claim.
"""

from __future__ import annotations

import hashlib
import json
import time

MIN_LABELS = 20
TASK_KINDS = ("character", "line", "angle", "pixel_shape")


def make_task(kind: str, item_id: str, content: str, allowed_types: list) -> dict:
    if kind not in TASK_KINDS:
        raise ValueError(f"unknown task kind: {kind}")
    if not allowed_types:
        raise ValueError("a task needs at least one allowed type")
    body = {"kind": kind, "item": item_id, "content": content, "types": sorted(set(allowed_types))}
    body["id"] = hashlib.sha256(json.dumps(body, sort_keys=True).encode("utf-8")).hexdigest()[:24]
    return body


def make_label(task: dict, labeller: str, chosen: str, at: float | None = None) -> dict:
    if chosen not in task["types"]:
        raise ValueError("the chosen type is not allowed for this task")
    row = {"task": task["id"], "labeller": labeller, "type": chosen,
           "at": round(at if at is not None else time.time(), 3), "supersedes": None}
    row["id"] = hashlib.sha256(json.dumps(row, sort_keys=True).encode("utf-8")).hexdigest()[:24]
    return row


def correct(previous: dict, labeller: str, chosen: str, task: dict) -> dict:
    """A correction is a new row. It names the row it supersedes; nothing is overwritten."""
    row = make_label(task, labeller, chosen)
    row["supersedes"] = previous["id"]
    row["id"] = hashlib.sha256(json.dumps(row, sort_keys=True).encode("utf-8")).hexdigest()[:24]
    return row


def current_labels(rows: list) -> list:
    """The effective label per (task, labeller): the latest row that nothing supersedes."""
    superseded = {r["supersedes"] for r in rows if r.get("supersedes")}
    live = [r for r in rows if r["id"] not in superseded]
    best = {}
    for r in sorted(live, key=lambda r: r["at"]):
        best[(r["task"], r["labeller"])] = r
    return list(best.values())


def agreement_export(rows: list) -> dict:
    labels = current_labels(rows)
    counts = {}
    for r in labels:
        counts[r["labeller"]] = counts.get(r["labeller"], 0) + 1
    ready = bool(counts) and all(n >= MIN_LABELS for n in counts.values())
    return {
        "ready": ready,
        "min_labels": MIN_LABELS,
        "labels_per_labeller": counts,
        "pairs": [(r["labeller"], r["type"]) for r in labels] if ready else [],
        "reason": "Every labeller has at least 20 labels." if ready
        else "Not enough data: each labeller needs at least 20 labels before the agreement test runs.",
    }
