"""Grid face presets: display bands over the logical grid. Pure rules, no storage.

A face is <face columns> x <face rows>. Column clusters are contiguous runs of the
logical columns (board order is kept). Row bands are contiguous runs of the logical
rows. Placement always uses the full logical grid; a face only groups it for display.
"""

from __future__ import annotations

from typing import Iterable


def balanced_partition(total: int, parts: int) -> list[tuple[int, int]]:
    """Split range(total) into `parts` contiguous runs; sizes differ by at most one, larger runs first."""
    if parts < 1:
        raise ValueError("a face needs at least one band")
    if parts > total:
        raise ValueError(f"cannot show {parts} bands over {total} lines")
    base, extra = divmod(total, parts)
    runs: list[tuple[int, int]] = []
    start = 0
    for i in range(parts):
        size = base + (1 if i < extra else 0)
        runs.append((start, start + size))
        start += size
    return runs


def face_maps(face_cols: int, face_rows: int, total_cols: int, rows: int = 64) -> dict:
    """Lookup tables from logical column/row to face column/row (1-based face numbers)."""
    col_runs = balanced_partition(total_cols, face_cols)
    row_runs = balanced_partition(rows, face_rows)
    col_to_face = [0] * total_cols
    for face_no, (a, b) in enumerate(col_runs, start=1):
        for c in range(a, b):
            col_to_face[c] = face_no
    row_to_face = [0] * rows
    for face_no, (a, b) in enumerate(row_runs, start=1):
        for r in range(a, b):
            row_to_face[r] = face_no
    return {
        "face_cols": face_cols,
        "face_rows": face_rows,
        "col_runs": col_runs,
        "row_runs": row_runs,
        "col_to_face": col_to_face,
        "row_to_face": row_to_face,
    }


def face_cell_for(maps: dict, logical_row_1: int, logical_col_0: int) -> tuple[int, int]:
    """Face (row, col), both 1-based, that displays a logical cell."""
    return maps["row_to_face"][logical_row_1 - 1], maps["col_to_face"][logical_col_0]


def members(maps: dict, face_row: int, face_col: int) -> Iterable[tuple[int, int]]:
    """Logical (row_1, col_0) pairs shown in one face cell."""
    r0, r1 = maps["row_runs"][face_row - 1]
    c0, c1 = maps["col_runs"][face_col - 1]
    for r in range(r0, r1):
        for c in range(c0, c1):
            yield r + 1, c


# Face presets as (face columns, face rows). Rows never exceed the 64 logical rows.
FACE_PRESETS: tuple[tuple[int, int], ...] = ((5, 12), (10, 26), (20, 30), (30, 30), (45, 64))

SLOTS = ("home", "second")
NICKNAME_MAX = 24


def validate_face_choice(slot: str, face_cols: int | None, face_rows: int | None, nickname: str | None):
    """Return (face_cols, face_rows, nickname) to store, or None to clear the slot. Raises ValueError."""
    if slot not in SLOTS:
        raise ValueError("unknown face slot")
    if face_cols is None and face_rows is None:
        return None
    if (face_cols, face_rows) not in FACE_PRESETS:
        raise ValueError("face must be one of the presets")
    nick = " ".join(str(nickname or "").split()) or None
    if nick is not None and len(nick) > NICKNAME_MAX:
        raise ValueError(f"nickname must be at most {NICKNAME_MAX} characters")
    return face_cols, face_rows, nick
