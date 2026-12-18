"""Wordbud limits and save rules. Pure logic.

A face holds at most FACE_WORD_LIMIT words and FACE_LINE_LIMIT lines. A line is every segment
between newlines, as a book's grid lines are counted. Screen wrapping never changes the count.
"""

from __future__ import annotations

FACE_WORD_LIMIT = 100_000
FACE_LINE_LIMIT = 7_500
WARN_RATIO = 0.9

DRAFT_SAVE_DELAY_MS = 3_500
SNAPSHOT_INTERVAL_S = 300


def count(text: str) -> tuple[int, int]:
    """Returns (words, lines). Empty text is zero lines."""
    if not text:
        return 0, 0
    return len(text.split()), len(text.split("\n"))


def face_status(words: int, lines: int) -> dict:
    warn = words >= FACE_WORD_LIMIT * WARN_RATIO or lines >= FACE_LINE_LIMIT * WARN_RATIO
    full = words >= FACE_WORD_LIMIT or lines >= FACE_LINE_LIMIT
    return {"words": words, "lines": lines, "warn": warn, "full": full}


def split_into_faces(text: str) -> list[str]:
    """Split text into faces on line boundaries. No face exceeds either limit, and no line is cut."""
    faces: list[str] = []
    current: list[str] = []
    words = 0
    for line in text.split("\n"):
        line_words = len(line.split())
        if current and (words + line_words > FACE_WORD_LIMIT or len(current) + 1 > FACE_LINE_LIMIT):
            faces.append("\n".join(current))
            current, words = [], 0
        current.append(line)
        words += line_words
    if current or not faces:
        faces.append("\n".join(current))
    return faces


def snapshot_due(last_snapshot_at: float | None, now: float, has_unsaved: bool, saved: bool) -> bool:
    """A grid snapshot is due every SNAPSHOT_INTERVAL_S while there are unsaved changes.
    Once the user saves, snapshots stop replacing the saved version."""
    if saved or not has_unsaved:
        return False
    if last_snapshot_at is None:
        return True
    return now - last_snapshot_at >= SNAPSHOT_INTERVAL_S


def snapshot_replaces_previous(saved: bool) -> bool:
    """An unsaved snapshot replaces the previous unsaved one. A saved version is never replaced."""
    return not saved
