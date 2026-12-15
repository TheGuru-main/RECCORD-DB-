"""Lookup geometry and elastic cloud. Pure logic, standard library only.

Cells are (row, col) on the logical grid: rows 1..64, columns 0..cols-1, columns wrap.
Distance: rows count in full. Columns count by their shorter wrapped gap, at half weight.
Elastic cloud: a hit keeps its lexical score when it sits near the search start, and is
pulled down smoothly as it moves away. Far hits are still returned, just ranked lower.
"""

from __future__ import annotations

GRID_ROWS = 64
DEFAULT_D = 3
DEFAULT_K = 5
ROW_WEIGHT = 1.0
COL_WEIGHT = 0.5


def col_gap(a: int, b: int, cols: int) -> int:
    d = abs(a - b) % cols
    return min(d, cols - d)


def cell_distance(cell, start, cols: int) -> float:
    r, c = cell
    r0, c0 = start
    return ROW_WEIGHT * abs(r - r0) + COL_WEIGHT * col_gap(c, c0, cols)


def elastic_radius(d: int = DEFAULT_D, k: int = DEFAULT_K) -> float:
    return float(d * k)


def cloud_score(lexical: float, cell, start, cols: int, radius: float | None = None) -> float:
    radius = radius or elastic_radius()
    pull = 1.0 / (1.0 + cell_distance(cell, start, cols) / radius)
    return lexical * pull


def edit_distance(a: str, b: str) -> int:
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def lexical_score(mode: str, query: str, candidate: str) -> float:
    q, c = query.lower(), candidate.lower()
    if mode == "exact":
        return 1.0 if c == q else 0.0
    if mode == "prefix":
        return 0.9 if c.startswith(q) else 0.0
    if mode == "fuzzy":
        if c.startswith(q):
            return 0.9
        edits = edit_distance(q, c)
        allowed = 0 if len(q) <= 2 else (1 if len(q) <= 5 else 2)
        if edits > allowed:
            return 0.0
        return round(max(0.0, 1.0 - edits / max(len(q), 1)) * 0.8, 4)
    raise ValueError(f"unknown mode: {mode}")


CRAWL_BUDGET = 7000


def crawl_budget_cells(start, cols: int, budget: int = CRAWL_BUDGET) -> list:
    """The grid crawler's candidate cells: the nearest cells to the start, up to the budget."""
    cells = [(r, c) for r in range(1, GRID_ROWS + 1) for c in range(cols)]
    cells.sort(key=lambda cell: (cell_distance(cell, start, cols), cell))
    return cells[:budget]


def crawl_slices(start, cols: int, rows: int = GRID_ROWS, k: int = CRAWL_BUDGET) -> list:
    """The whole face, split into slices of k cells, nearest the start first.
    Slice 0 is the first crawl. Reading every slice covers the whole face."""
    cells = [(r, c) for r in range(1, rows + 1) for c in range(cols)]
    cells.sort(key=lambda cell: (cell_distance(cell, start, cols), cell))
    return [cells[i:i + k] for i in range(0, len(cells), k)]

