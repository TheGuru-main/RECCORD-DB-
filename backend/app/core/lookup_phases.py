"""Lookup phases: lexicon word forms, word quality, phrase and alphabet scores, one combined score. Pure logic."""

from __future__ import annotations

from app.core.lookup_geometry import cell_distance, elastic_radius, lexical_score

SUFFIXES = (("ies", "y"), ("es", ""), ("s", ""), ("ing", ""), ("ed", ""))
WEIGHTS = {"phrase": 0.5, "word": 0.3, "alphabet": 0.2}
NO_CELL_PULL = 0.8


def word_forms(word: str) -> set:
    w = word.lower()
    forms = {w}
    for suffix, replacement in SUFFIXES:
        if w.endswith(suffix) and len(w) - len(suffix) >= 3:
            forms.add(w[: -len(suffix)] + replacement)
    return forms


def word_quality(query_word: str, index_word: str) -> float:
    q, i = query_word.lower(), index_word.lower()
    if i == q:
        return 1.0
    if i in word_forms(q):
        return 0.9
    if len(q) >= 3 and i.startswith(q):
        return 0.85
    return 0.0


def phrase_score(query_words: list, found: dict) -> float:
    if not query_words:
        return 0.0
    return sum(1 for w in query_words if found.get(w, 0) > 0) / len(query_words)


def word_best(found: dict) -> float:
    return max(found.values()) if found else 0.0


def alphabet_score(mode: str, query: str, name: str) -> float:
    return lexical_score(mode, query, name) if name else 0.0


def pull_for(cell, start, cols: int, radius: float | None = None) -> float:
    if cell is None:
        return NO_CELL_PULL
    radius = radius or elastic_radius()
    return 1.0 / (1.0 + cell_distance(cell, start, cols) / radius)


def combine(phrase: float, word: float, alpha: float, pull: float) -> float:
    return round(pull * (WEIGHTS["phrase"] * phrase + WEIGHTS["word"] * word + WEIGHTS["alphabet"] * alpha), 4)
