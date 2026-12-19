"""Four-axis identifier for images and objects. Deterministic, with no learned embedding. Pure logic.

Axes, each in [0, 1):
  x1 row      (row - 1) / 64
  x2 column   column / 1331
  x3 letter   first letter index / letter span
  x4 replica  replica / 5

sample_value implements the expression as given:
  (StartRow / 1331) * (column / 1331) * (1331 / 1331) * (64 / 1331) / 64
which simplifies to StartRow * column / 1331**3.

fourier_signature is a PLACEHOLDER method: the magnitudes of the first bins of the discrete Fourier
transform of a letter-index chain. It is deterministic and labelled as such until the real definition is confirmed.
"""

from __future__ import annotations

import math

GRID_ROWS = 64
GRID_COLS = 1331
REPLICAS = 5


def start_row(first_letter_sum: int, name_sum: int) -> int:
    """GSP start row: ((L + S - 1) mod 64) + 1, as used by placement."""
    return ((first_letter_sum + name_sum - 1) % GRID_ROWS) + 1


def sample_value(start_row_value: int, column: int) -> float:
    return (start_row_value / 1331) * (column / 1331) * (1331 / 1331) * (64 / 1331) / 64


def axes(row: int, column: int, first_index: int, letter_span: int, replica: int) -> tuple:
    return (
        round((row - 1) / GRID_ROWS, 6),
        round(column / GRID_COLS, 6),
        round(first_index / max(letter_span, 1), 6),
        round(replica / REPLICAS, 6),
    )


def fourier_signature(seq, bins: int = 8) -> list:
    n = len(seq)
    if n == 0:
        return [0.0] * bins
    out = []
    for m in range(bins):
        re_ = sum(seq[t] * math.cos(2 * math.pi * m * t / n) for t in range(n))
        im_ = sum(seq[t] * math.sin(2 * math.pi * m * t / n) for t in range(n))
        out.append(round(math.hypot(re_, im_) / n, 6))
    return out


def identify(*, index_chain, row: int, column: int, first_index: int, letter_span: int, replica: int) -> dict:
    return {
        "axes": axes(row, column, first_index, letter_span, replica),
        "sample": round(sample_value(row, column), 15),
        "signature": fourier_signature(list(index_chain)),
        "signature_method": "placeholder-dft",
    }


def distance(a, b) -> float:
    return math.sqrt(sum((x - y) ** 2 for x, y in zip(a, b)))
