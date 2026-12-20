"""Crawl K as a ranking helper for OCR results. Pure logic.

The crawler reads FORWARD_K cells forward from the entry, and each forward step looks BACKWARD_K rows back
at BACKWARD_D. A result's crawl step is how far the crawl had to go to reach it. The helper ranks results
so nearer steps come first, using the same constants as the crawler. It does not change what is read.
"""

from __future__ import annotations

FORWARD_K = 85001
BACKWARD_K = 5
BACKWARD_D = 1


def crawl_step(found_at: int, entry: int, total: int = FORWARD_K) -> int:
    """Forward steps from the entry to a cell, wrapping over the crawl length."""
    return (found_at - entry) % max(total, 1)


def rank_score(step: int, total: int = FORWARD_K) -> float:
    """1.0 at the entry, falling linearly to 0.0 at the far end of the crawl."""
    if total <= 1:
        return 1.0
    return round(1.0 - step / (total - 1), 6)


def rank(results: list, entry: int) -> list:
    """results: dicts with a 'found_at' cell index. Returns them ordered nearest first, with 'rank' added."""
    scored = []
    for r in results:
        step = crawl_step(r["found_at"], entry)
        scored.append({**r, "crawl_step": step, "rank": rank_score(step)})
    scored.sort(key=lambda r: (-r["rank"], r["found_at"]))
    return scored


def combined_rank(step: int, confidence: float, similarity: float, total: int = FORWARD_K) -> float:
    """0.50 * crawl rank + 0.30 * OCR confidence + 0.20 * similarity. All inputs clamped to [0, 1]."""
    c = min(1.0, max(0.0, float(confidence)))
    s_ = min(1.0, max(0.0, float(similarity)))
    return round(min(1.0, max(0.0, 0.50 * rank_score(step, total) + 0.30 * c + 0.20 * s_)), 6)

