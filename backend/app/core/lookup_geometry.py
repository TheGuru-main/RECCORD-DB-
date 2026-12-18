"""Lexical matching for lookup: exact, prefix and typo-tolerant comparison. Pure logic.

Distance, ring and slice counting were removed. The crawl itself lives in crawler.py.
"""

from __future__ import annotations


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
