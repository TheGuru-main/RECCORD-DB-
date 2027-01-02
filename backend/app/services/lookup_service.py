"""Lookup: a single search over the crawl.

The crawl is the forward walk of K = 85,001 cells from the entry, each with a backward
perturbation of 5 rows at D = 1. Every record in a crawled cell is matched on its own name and
description, and document words from the word index are added for the same records.
Scores order the results internally and are never returned.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.crawler import crawl
from app.core.gsp import GRID_COLS
from app.core.lookup import exact_cells
from app.core.lookup_geometry import lexical_score
from app.core.lookup_phases import alphabet_score, combine, phrase_score, word_best, word_quality
from app.core.scripts import detect_language
from app.core.word_index import plain_text, words_of
from app.models.grid import GridEntry, GridInstance
from app.services.word_index_service import phrase_candidates

DEFAULT_MODE = "fuzzy"


def _best(qwords: list, words: set) -> dict:
    out = {}
    for qw in qwords:
        q = max((word_quality(qw, w) for w in words), default=0.0)
        if q > 0:
            out[qw] = q
    return out


def _source_map(db, doc_found: dict) -> dict:
    """For each matched object, the original file of every document whose words matched."""
    import hashlib
    from uuid import UUID
    from sqlalchemy import select
    from app.models.ocr_job import OcrJob

    wanted = {k: (f.get("attachments") or set()) for k, f in doc_found.items() if f.get("attachments")}
    ids = []
    for k in wanted:
        try:
            ids.append(UUID(k))
        except ValueError:
            pass
    if not ids:
        return {}
    jobs = db.scalars(select(OcrJob).where(OcrJob.object_id.in_(ids), OcrJob.status == "done")).all()
    out: dict = {}
    for job in jobs:
        att = hashlib.sha256(job.key.encode("utf-8")).hexdigest()[:32]
        okey = str(job.object_id)
        if att in wanted.get(okey, set()):
            out.setdefault(okey, []).append({"object_id": okey, "key": job.key,
                                             "filename": job.filename, "content_type": job.content_type})
    return out


def run_lookup(db: Session, *, tenant_key: str, query: str, language=None, mode=None, face=None,
               author_user_id=None, visible_placements=None, **_unused) -> dict:
    mode = mode or DEFAULT_MODE
    qwords = words_of(query) or [query.strip().lower()]
    start = exact_cells(query, language or detect_language(query))[0]

    plan = crawl(start, GRID_COLS)
    indexes = {(r - 1) * GRID_COLS + c for r, c in plan["cells"]}

    inst = db.scalar(select(GridInstance).where(GridInstance.tenant_key == tenant_key))
    entries = []
    doc_found: dict = {}
    if inst is not None:
        stmt = select(GridEntry).where(GridEntry.instance_id == inst.id)
        if visible_placements is not None:
            if visible_placements:
                stmt = stmt.where(GridEntry.placement_id.in_(sorted(visible_placements)))
            else:
                stmt = stmt.where(GridEntry.id.is_(None))
        entries = [e for e in db.scalars(stmt).all() if e.cell_index in indexes]
        doc_found = {str(k): v for k, v in phrase_candidates(db, inst.id, qwords).items()
                     if visible_placements is None or str(k) in visible_placements}

    best: dict = {}
    for e in entries:
        k = str(e.placement_id)
        if k not in best or e.revision > best[k].revision:
            best[k] = e
    entries = list(best.values())

    hits: dict = {}
    found: dict = {}
    for e in entries:
        key = str(e.placement_id)
        if key in hits:
            continue
        name_words = set(words_of(e.object_name))
        desc_words = set(words_of(plain_text(e.description)))
        name_hit = _best(qwords, name_words)
        desc_hit = _best(qwords, desc_words)
        words = dict(name_hit)
        for k, v in desc_hit.items():
            words[k] = max(words.get(k, 0), v)
        fields = set()
        if name_hit:
            fields.add("name")
        if desc_hit:
            fields.add("description")
        hits[key] = {"name": e.object_name, "description": e.description or "", "revision": e.revision,
                     "marker": e.marker or ""}
        found[key] = {"words": words, "fields": fields}

    for key, f in doc_found.items():
        slot = found.setdefault(key, {"words": {}, "fields": set()})
        for w, q in f.get("words", {}).items():
            slot["words"][w] = max(slot["words"].get(w, 0), q)
        slot["fields"] |= set(f.get("fields", []))
        slot.setdefault("attachments", set()).update(f.get("attachments", set()))
        if key not in hits:
            hits[key] = {"name": f.get("name") or "(unnamed)", "description": f.get("description", ""),
                         "revision": None, "marker": ""}

    source_map = _source_map(db, doc_found)
    if author_user_id is not None and hits:
        from uuid import UUID
        from app.models.object import ObjectRecord
        ids = []
        for k in hits:
            try:
                ids.append(UUID(k))
            except ValueError:
                pass
        mine = set()
        if ids:
            mine = {str(i) for i in db.scalars(select(ObjectRecord.id).where(
                ObjectRecord.author_user_id == author_user_id, ObjectRecord.id.in_(ids))).all()}
        hits = {k: v for k, v in hits.items() if k in mine}
    scored = []
    for key, h in hits.items():
        f = found.get(key, {"words": {}, "fields": set()})
        words = f["words"]
        name = h["name"]
        alpha = alphabet_score(mode, query, name) if name and name != "(unnamed)" else 0.0
        score = combine(phrase_score(qwords, words), word_best(words), alpha)
        if score <= 0:
            continue
        scored.append((score, {
            "placement_id": key,
            "object_id": key,
            "name": name,
            "description": h["description"],
            "revision": h["revision"],
            "marker": h["marker"],
            "matched": sorted(words.keys()),
            "fields": sorted(f["fields"]),
            "sources": source_map.get(key, []) if "document" in f["fields"] else [],
            "editable": bool(inst is not None and inst.access_rule == "mutable"),
        }))
    scored.sort(key=lambda t: (-t[0], t[1]["name"]))
    return {"hits": [row for _, row in scored]}
