"""Grid crawler: forward traversal, backward perturbation and elastic cloud around the entry cell.

Pure logic. Width comes from the grid face (1331 columns); rows are 64.
Forward walks away from the entry in steps of FORWARD_D rows and one column.
Backward steps back from the entry by BACKWARD_D rows per step, for BACKWARD_K steps.
Elastic cloud covers the entry's neighbourhood: rows within ELASTIC_RADIUS and columns within
ELASTIC_FIRST_LETTER_RADIUS.
"""

from __future__ import annotations

GRID_ROWS = 64
FORWARD_K = 250
FORWARD_D = 5
BACKWARD_K = 5
BACKWARD_D = 1
ELASTIC_RADIUS = 1
ELASTIC_FIRST_LETTER_RADIUS = 1


def _row(r: int, rows: int = GRID_ROWS) -> int:
    return (r - 1) % rows + 1


def _col(c: int, cols: int) -> int:
    return c % cols


def forward_cells(start, cols: int, rows: int = GRID_ROWS, k: int = FORWARD_K, d: int = FORWARD_D) -> list:
    r0, c0 = start
    return [(_row(r0 + i * d, rows), _col(c0 + i, cols)) for i in range(k)]


def backward_cells(start, cols: int, rows: int = GRID_ROWS, k: int = BACKWARD_K, d: int = BACKWARD_D) -> list:
    r0, c0 = start
    return [(_row(r0 - i * d, rows), _col(c0 - i, cols)) for i in range(1, k + 1)]


def elastic_cells(primary, cols: int, rows: int = GRID_ROWS,
                  radius: int = ELASTIC_RADIUS, first_radius: int = ELASTIC_FIRST_LETTER_RADIUS) -> list:
    r0, c0 = primary
    out = []
    for dr in range(-radius, radius + 1):
        for dc in range(-first_radius, first_radius + 1):
            out.append((_row(r0 + dr, rows), _col(c0 + dc, cols)))
    return out


def crawl_plan(start, cols: int, rows: int = GRID_ROWS) -> dict:
    """Every cell the default lookup reads, in order, without duplicates, with the crawl parameters."""
    cells = list(dict.fromkeys(elastic_cells(start, cols, rows)
                               + forward_cells(start, cols, rows)
                               + backward_cells(start, cols, rows)))
    return {
        "cells": cells,
        "counts": {
            "elastic": len(elastic_cells(start, cols, rows)),
            "forward": len(forward_cells(start, cols, rows)),
            "backward": len(backward_cells(start, cols, rows)),
        },
        "params": {
            "forward_k": FORWARD_K, "forward_d": FORWARD_D,
            "backward_k": BACKWARD_K, "backward_d": BACKWARD_D,
            "elastic_radius": ELASTIC_RADIUS, "elastic_first_letter_radius": ELASTIC_FIRST_LETTER_RADIUS,
        },
    }
