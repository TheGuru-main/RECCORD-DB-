"""Lookup: one crawl from the entry point. Records and their matched words are returned together.

The crawl is the forward walk of K = 85,001 cells, each with a backward perturbation of 5 rows at D = 1.
Scores order the results internally; they are not returned.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.crawler import crawl
from app.core.gsp import GRID_COLS
from app.core.lookup import exact_cells, fuzzy_cells, prefix_cells
from app.core.lookup_phases import alphabet_score, combine, phrase_score, word_best
from app.core.scripts import detect_language
from app.core.word_index import words_of
from app.models.grid import GridEntry, GridInstance
from app.services.word_index_service import phrase_candidates

MODE_CELLS = {"exact": exact_cells, "prefix": prefix_cells, "fuzzy": fuzzy_cells}


def run_lookup(db: Session, *, tenant_key: str, query: str, language, mode: str, face=None,
               rings: int = 0, full: bool = False) -> dict:
    """rings and full are accepted for compatibility and have no effect."""
    if mode not in MODE_CELLS:
        raise ValueError(f"unknown lookup mode: {mode}")
    qwords = words_of(query) or [query.strip().lower()]
    start = exact_cells(query, language or detect_language(query))[0]

    word_cells = []
    for w in qwords:
        word_cells += MODE_CELLS[mode](w, language or detect_language(w))

    plan = crawl(start, GRID_COLS)
    indexes = {(r - 1) * GRID_COLS + c for r, c in set(word_cells) | set(plan["cells"])}

    inst = db.scalar(select(GridInstance).where(GridInstance.tenant_key == tenant_key))
    entries = []
    found: dict = {}
    if inst is not None:
        entries = [e for e in db.scalars(select(GridEntry).where(GridEntry.instance_id == inst.id)).all()
                   if e.cell_index in indexes]
        found = {str(k): v for k, v in phrase_candidates(db, inst.id, qwords).items()}

    parents = {str(e.parent_placement_id) for e in entries if e.parent_placement_id}
    hits: dict = {}
    for e in entries:
        key = str(e.placement_id)
        if key in parents or key in hits:
            continue
        hits[key] = {"name": e.object_name, "description": e.description or "",
                     "revision": e.revision, "marker": e.marker or ""}
    for key, h in found.items():
        if key not in hits:
            hits[key] = {"name": h["name"] or "(unnamed)", "description": h["description"],
                         "revision": None, "marker": ""}

    scored = []
    for key, h in hits.items():
        f = found.get(key) or {}
        words = f.get("words", {})
        name = h["name"]
        alpha = alphabet_score(mode, query, name) if name and name != "(unnamed)" else 0.0
        score = combine(phrase_score(qwords, words), word_best(words), alpha)
        if score <= 0:
            continue
        scored.append((score, {
            "kind": "record" if key in {str(e.placement_id) for e in entries} else "word",
            "placement_id": key,
            "object_id": key,
            "name": name,
            "description": h["description"],
            "revision": h["revision"],
            "marker": h["marker"],
            "matched": sorted(words.keys()),
            "fields": sorted(f.get("fields", [])),
        }))
    scored.sort(key=lambda t: (-t[0], t[1]["name"]))
    return {"hits": [row for _, row in scored]}
