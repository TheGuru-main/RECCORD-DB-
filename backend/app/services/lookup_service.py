"""Lookup over a grid instance: exact, prefix, or fuzzy, with optional face cells."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.gsp import GRID_COLS
from app.core.grid_face import face_cell_for, face_maps
from app.core.lookup import exact_cells, fuzzy_cells, match, prefix_cells
from app.models.grid import GridEntry, GridInstance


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
    if mode == "exact":
        cells = exact_cells(query, language)
    elif mode == "prefix":
        cells = prefix_cells(query, language)
    else:
        cells = fuzzy_cells(query, language)

    inst = db.scalar(select(GridInstance).where(GridInstance.tenant_key == tenant_key))
    if inst is None:
        return {"cells_checked": len(cells), "hits": []}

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
    return {"cells_checked": len(cells), "hits": list(hits.values())}
