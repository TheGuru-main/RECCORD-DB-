"""Lookup over a grid instance: exact, prefix, or fuzzy, with optional face cells."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.gsp import GRID_COLS
from app.core.grid_face import face_cell_for, face_maps
from app.core.lookup import exact_cells, fuzzy_cells, match, prefix_cells
from app.core.lookup_geometry import (
    COL_WEIGHT, DEFAULT_D, DEFAULT_K, ROW_WEIGHT, cell_distance, cloud_score, elastic_radius, lexical_score,
)
from app.models.grid import GridEntry, GridInstance
from app.services.word_index_service import word_hits


def detect_language(text: str) -> str:
    """Pick the board from the script of the typed text. Latin text defaults to English."""
    for ch in text:
        code = ord(ch)
        if 0x0600 <= code <= 0x06FF:
            return "ar"
        if 0x0370 <= code <= 0x03FF:
            return "el"
        if 0x0400 <= code <= 0x04FF:
            return "ru"
    return "en"


def run_lookup(
    db: Session,
    *,
    tenant_key: str,
    query: str,
    language: str | None,
    mode: str,
    face: tuple[int, int] | None,
    rings: int = 0,
) -> dict:
    language = language or detect_language(query)
    if mode == "exact":
        cells = exact_cells(query, language)
    elif mode == "prefix":
        cells = prefix_cells(query, language)
    else:
        cells = fuzzy_cells(query, language)

    inst = db.scalar(select(GridInstance).where(GridInstance.tenant_key == tenant_key))
    if inst is None:
        return {"cells_checked": len(cells), "hits": []}

    from app.core.lookup_geometry import CRAWL_BUDGET, crawl_budget_cells
    budget = crawl_budget_cells(exact_cells(query, language)[0], GRID_COLS, CRAWL_BUDGET)
    cells = list(dict.fromkeys(list(cells) + budget))
    indexes = sorted({(row - 1) * GRID_COLS + col for row, col in cells})
    entries = db.scalars(
        select(GridEntry).where(GridEntry.instance_id == inst.id, GridEntry.cell_index.in_(indexes))
    ).all()

    parents = {e.parent_placement_id for e in entries if e.parent_placement_id}
    maps = face_maps(face[0], face[1], GRID_COLS) if face else None

    hits: dict[str, dict] = {}
    for e in entries:
        if e.placement_id in parents:
            continue  # superseded by a later revision
        if e.placement_id in hits:
            continue
        if not match(mode, query, e.object_name):
            continue
        hit = {
            "placement_id": e.placement_id,
            "name": e.object_name,
            "description": e.description,
            "revision": e.revision,
            "marker": e.marker,
            "cell": {"row": e.start_row, "col": e.start_col},
            "face": None,
        }
        if maps:
            fr, fc = face_cell_for(maps, e.start_row, e.start_col)
            hit["face"] = {"row": fr, "col": fc}
        hits[e.placement_id] = hit
    start_row, start_col = exact_cells(query, language)[0]
    start = (start_row, start_col)
    scored = []
    for h in hits.values():
        cell = (h["cell"]["row"], h["cell"]["col"])
        lex = lexical_score(mode, query, h["name"])
        h["lexical"] = lex
        h["distance"] = round(cell_distance(cell, start, GRID_COLS), 2)
        h["score"] = round(cloud_score(lex, cell, start, GRID_COLS), 4)
        scored.append(h)
    scored.sort(key=lambda h: (-h["score"], h["distance"], h["name"]))
    words = word_hits(db, inst.id, query)
    seen = {h.get("object_id") for h in scored}
    scored = scored + [w for w in words if w["object_id"] not in seen]
    return {
        "cells_checked": len(cells),
        "hits": scored,
        "formula": {
            "start": {"row": start_row, "col": start_col},
            "row_weight": ROW_WEIGHT,
            "col_weight": COL_WEIGHT,
            "d": DEFAULT_D,
            "k": DEFAULT_K,
            "elastic_radius": elastic_radius(),
        },
    }
