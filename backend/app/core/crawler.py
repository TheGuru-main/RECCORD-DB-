"""Grid crawler: one forward walk plus a backward perturbation per forward step. Pure logic.

Forward: K_FORWARD = 85,001 steps from the entry, in row-major order, wrapping over the whole grid.
Backward: from every forward cell, K_BACK = 5 steps of D_BACK = 1 row, wrapping at the top and
bottom edges, with the column held fixed. A cell reached twice counts once.

Assumptions awaiting confirmation: row-major forward order, rows as the backward axis, row wrap,
and overlap counted once. Placement (5 splits, D = 3) is separate and unchanged.
"""

from __future__ import annotations

GRID_ROWS = 64
K_FORWARD = 85001
K_BACK = 5
D_BACK = 1


def crawl(start, cols: int, rows: int = GRID_ROWS, k_forward: int = K_FORWARD,
          k_back: int = K_BACK, d_back: int = D_BACK) -> dict:
    r0, c0 = start
    total = rows * cols
    base = (r0 - 1) * cols + c0
    steps = min(k_forward, total)
    seen: set = set()
    cells: list = []
    for i in range(steps):
        flat = (base + i) % total
        fr = flat // cols + 1
        fc = flat % cols
        for dr in range(0, k_back + 1):
            br = (fr - dr * d_back - 1) % rows + 1
            cell = (br, fc)
            if cell not in seen:
                seen.add(cell)
                cells.append(cell)
    return {
        "cells": cells,
        "forward_steps": steps,
        "backward_steps": k_back,
        "backward_d": d_back,
        "unique_cells": len(cells),
    }


def crawl_plan(start, cols: int, rows: int = GRID_ROWS) -> dict:
    """Compatibility wrapper: same result as crawl(), with the parameters the lookup reports."""
    out = crawl(start, cols, rows)
    out["params"] = {"forward_k": K_FORWARD, "backward_k": K_BACK, "backward_d": D_BACK}
    out["counts"] = {"forward": out["forward_steps"], "backward": out["unique_cells"] - out["forward_steps"]}
    return out
