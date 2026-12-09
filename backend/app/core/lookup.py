"""Lookup rules: exact, prefix, and fuzzy matching, plus the grid crawl order.

Pure logic. The same letter chain and start-row formula as placement finds the cells
where a name would sit, so lookup and placement always agree.
"""

from __future__ import annotations

from app.core.boards import letter_chain
from app.core.gsp import GRID_COLS, GRID_ROWS, NUM_SPLITS, RACK_JUMP, compute_start_row, normalize_label

MODES = ("exact", "prefix", "fuzzy")


def key(text: str) -> str:
    return normalize_label(text).lower()


def fuzzy_threshold(length: int) -> int:
    """Typos allowed: none for very short queries, one for short, two for longer."""
    if length <= 2:
        return 0
    if length <= 5:
        return 1
    return 2


def levenshtein(a: str, b: str) -> int:
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def match(mode: str, query: str, candidate: str) -> bool:
    q, c = key(query), key(candidate)
    if mode == "exact":
        return c == q
    if mode == "prefix":
        return c.startswith(q)
    if mode == "fuzzy":
        return c.startswith(q) or levenshtein(q, c) <= fuzzy_threshold(len(q))
    raise ValueError(f"unknown lookup mode: {mode}")


def exact_cells(name: str, language: str | None) -> list[tuple[int, int]]:
    """(row, col) for replicas k = 0..4 of a name, exactly where placement would write it."""
    label = normalize_label(name)
    chain = letter_chain(label, language)
    start = compute_start_row(len(label), sum(chain))
    return [
        ((start - 1 + k * RACK_JUMP) % GRID_ROWS + 1, (chain[0] + k) % GRID_COLS)
        for k in range(NUM_SPLITS)
    ]


def _first_column(text: str, language: str | None) -> int:
    return letter_chain(normalize_label(text), language)[0]


def prefix_cells(prefix: str, language: str | None) -> list[tuple[int, int]]:
    """Every row of the columns a name starting with this prefix can occupy."""
    c = _first_column(prefix, language)
    cols = [(c + k) % GRID_COLS for k in range(NUM_SPLITS)]
    return [(row, col) for col in cols for row in range(1, GRID_ROWS + 1)]


def fuzzy_cells(query: str, language: str | None) -> list[tuple[int, int]]:
    """Prefix columns widened by one on the left, so a wrong first letter still lands near."""
    c = _first_column(query, language)
    cols = sorted({(c + k) % GRID_COLS for k in range(-1, NUM_SPLITS)})
    return [(row, col) for col in cols for row in range(1, GRID_ROWS + 1)]


def crawl_order(name: str, language: str | None, rings: int = 0) -> list[tuple[int, int]]:
    """Cells to check, nearest first: the exact cells, then the same cells shifted up and down by one row per ring."""
    base = exact_cells(name, language)
    seen: set[tuple[int, int]] = set()
    ordered: list[tuple[int, int]] = []
    for ring in range(rings + 1):
        for shift in ([0] if ring == 0 else [ring, -ring]):
            for row, col in base:
                cell = ((row - 1 + shift) % GRID_ROWS + 1, col)
                if cell not in seen:
                    seen.add(cell)
                    ordered.append(cell)
    return ordered
