"""Lookup: one pass over the grid. Full phrase, single word and alphabet phases are scored together."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.gsp import GRID_COLS
from app.core.grid_face import face_cell_for, face_maps
from app.core.lookup import exact_cells, fuzzy_cells, prefix_cells
from app.core.lookup_geometry import CRAWL_BUDGET, cell_distance, crawl_slices, elastic_radius
from app.core.lookup_phases import WEIGHTS, alphabet_score, combine, phrase_score, pull_for, word_best
from app.core.scripts import detect_language
from app.core.word_index import words_of
from app.models.grid import GridEntry, GridInstance
from app.services.word_index_service import phrase_candidates

MODE_CELLS = {"exact": exact_cells, "prefix": prefix_cells, "fuzzy": fuzzy_cells}


def run_lookup(db: Session, *, tenant_key: str, query: str, language, mode: str, face, rings: int = 0,
               full: bool = False) -> dict:
    if mode not in MODE_CELLS:
        raise ValueError(f"unknown lookup mode: {mode}")
    qwords = words_of(query) or [query.strip().lower()]
    primary = language or detect_language(query)
    start = exact_cells(query, primary)[0]

    word_cells = []
    for w in qwords:
        word_cells += MODE_CELLS[mode](w, language or detect_language(w))
    slices = crawl_slices(start, GRID_COLS, k=CRAWL_BUDGET)
    take = slices if full else slices[:1]
    cells = list(dict.fromkeys(word_cells + [c for sl in take for c in sl]))
    indexes = sorted({(r - 1) * GRID_COLS + c for r, c in cells})

    inst = db.scalar(select(GridInstance).where(GridInstance.tenant_key == tenant_key))
    entries = []
    found: dict = {}
    if inst is not None:
        entries = db.scalars(select(GridEntry).where(GridEntry.instance_id == inst.id,
                                                     GridEntry.cell_index.in_(indexes))).all()
        found = phrase_candidates(db, inst.id, qwords)

    parents = {e.parent_placement_id for e in entries if e.parent_placement_id}
    maps = face_maps(face[0], face[1], GRID_COLS) if face else None
    radius = elastic_radius()

    hits: dict = {}
    for e in entries:
        key = str(e.placement_id)
        if e.placement_id in parents or key in hits:
            continue
        hits[key] = {"name": e.object_name, "description": e.description or "", "revision": e.revision,
                     "marker": e.marker or "", "cell": (e.start_row, e.start_col)}
    for key, h in found.items():
        k = str(key)
        if k not in hits:
            hits[k] = {"name": h["name"] or "(unnamed)", "description": h["description"], "revision": None,
                       "marker": "", "cell": None}

    out = []
    for key, h in hits.items():
        f = found.get(key) or found.get(_uuid_or_str(key), {})
        words = f.get("words", {}) if f else {}
        fields = sorted(f.get("fields", [])) if f else []
        name = h["name"]
        cell = h["cell"]
        alpha = alphabet_score(mode, query, name) if name and name != "(unnamed)" else 0.0
        phrase = phrase_score(qwords, words)
        word = word_best(words)
        pull = pull_for(cell, start, GRID_COLS, radius)
        score = combine(phrase, word, alpha, pull)
        if score <= 0:
            continue
        row = {
            "kind": "record" if cell else "word",
            "placement_id": key,
            "object_id": key,
            "name": name,
            "description": h["description"],
            "revision": h["revision"],
            "marker": h["marker"],
            "cell": ({"row": cell[0], "col": cell[1]} if cell else None),
            "face": None,
            "matched": sorted(words.keys()),
            "fields": fields,
            "phrase": round(phrase, 4),
            "word": round(word, 4),
            "alphabet": round(alpha, 4),
            "distance": round(cell_distance(cell, start, GRID_COLS), 2) if cell else None,
            "score": score,
        }
        if maps and cell:
            fr, fc = face_cell_for(maps, cell[0], cell[1])
            row["face"] = {"row": fr, "col": fc}
        out.append(row)

    out.sort(key=lambda x: (-x["score"], x["distance"] if x["distance"] is not None else 1e9, x["name"]))
    return {
        "cells_checked": len(cells),
        "hits": out,
        "formula": {
            "phases": ["full phrase", "single word", "alphabet"],
            "weights": WEIGHTS,
            "start": {"row": start[0], "col": start[1]},
            "d": 3,
            "k": 5,
            "crawl_budget": CRAWL_BUDGET,
            "slices_read": len(take),
            "elastic_radius": radius,
            "no_cell_pull": 0.8,
        },
    }


def _uuid_or_str(key):
    return key
