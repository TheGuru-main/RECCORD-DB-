"""Word index service: index a commit, and find records by words across the whole grid."""

from __future__ import annotations

import logging

from sqlalchemy import delete, or_, select
from sqlalchemy.orm import Session

from app.core.word_index import plain_text, words_of
from app.core.lookup_phases import word_forms, word_quality
from app.models.grid_words import GridWord

log = logging.getLogger("word_index")
SNIPPET = 240


def index_object(db: Session, instance_id, object_id, name: str | None, description: str | None) -> None:
    description = plain_text(description)
    db.execute(delete(GridWord).where(GridWord.instance_id == instance_id, GridWord.object_id == object_id,
                                      GridWord.field.in_(("name", "description"))))
    for field, text in (("name", name), ("description", description)):
        snippet = " ".join(str(text or "").split())[:SNIPPET]
        for w in set(words_of(text)):
            db.add(GridWord(instance_id=instance_id, word=w[:64], object_id=object_id,
                            field=field, snippet=snippet))


def index_commit(db: Session, principal, record, data) -> None:
    """Called inside the commit's own transaction. Never breaks the commit."""
    try:
        from app.services.grid_face_service import instance_for
        if principal.account_type == "regular" and principal.user is not None:
            kind, tenant = "regular", principal.user.id
        elif principal.organisation is not None:
            kind, tenant = "organisation", principal.organisation.id
        else:
            return
        inst = instance_for(db, kind=kind, tenant_id=tenant)
        index_object(db, inst.id, record.id, record.name, getattr(data, "description", None))
    except Exception:
        log.exception("word index skipped for one commit")


def word_hits(db: Session, instance_id, query: str) -> list[dict]:
    """Records whose name or description contains the query's words, ranked by how many words match."""
    qwords = words_of(query)
    if not qwords:
        return []
    clauses = []
    for w in qwords:
        clauses.append(GridWord.word == w)
        if len(w) >= 3:
            clauses.append(GridWord.word.like(w + "%"))
    rows = db.scalars(select(GridWord).where(GridWord.instance_id == instance_id, or_(*clauses))).all()
    by_obj: dict = {}
    for r in rows:
        h = by_obj.setdefault(r.object_id, {"matched": set(), "fields": set(), "name": "", "description": ""})
        for w in qwords:
            if r.word == w or (len(w) >= 3 and r.word.startswith(w)):
                h["matched"].add(w)
        h["fields"].add(r.field)
        if r.field == "name" and r.snippet:
            h["name"] = r.snippet
        if r.field == "description" and r.snippet:
            h["description"] = r.snippet
    out = []
    for oid, h in by_obj.items():
        cover = len(h["matched"]) / len(qwords)
        out.append({
            "kind": "word",
            "object_id": str(oid),
            "name": h["name"] or "(unnamed)",
            "description": h["description"],
            "matched": sorted(h["matched"]),
            "fields": sorted(h["fields"]),
            "score": round(cover, 4),
        })
    out.sort(key=lambda x: (-x["score"], x["name"]))
    return out


def index_document(db: Session, instance_id, object_id, text: str, attachment: str = "") -> int:
    """Index one attachment's words. Replaces only that attachment's earlier words on the object."""
    db.execute(delete(GridWord).where(GridWord.instance_id == instance_id, GridWord.object_id == object_id,
                                      GridWord.field == "document", GridWord.attachment == attachment))
    snippet = " ".join(str(text or "").split())[:SNIPPET]
    words = sorted(set(words_of(text)))[:5000]
    for w_ in words:
        db.add(GridWord(instance_id=instance_id, word=w_[:64], object_id=object_id,
                        field="document", snippet=snippet, attachment=attachment[:64]))
    return len(words)


def reindex_owner(db: Session, instance_id, objects) -> int:
    """Rebuild name and description words for the owner's objects. Document words come from OCR jobs."""
    n = 0
    for obj in objects:
        index_object(db, instance_id, obj.id, obj.name, getattr(obj, "description", None))
        n += 1
    return n


def phrase_candidates(db: Session, instance_id, qwords: list) -> dict:
    """Per record: which query words it holds (best quality per word), the fields matched, and its snippets."""
    if not qwords:
        return {}
    clauses = []
    for q in qwords:
        for form in word_forms(q):
            clauses.append(GridWord.word == form)
            if len(form) >= 3:
                clauses.append(GridWord.word.like(form + "%"))
    rows = db.scalars(select(GridWord).where(GridWord.instance_id == instance_id, or_(*clauses))).all()
    out: dict = {}
    for r in rows:
        h = out.setdefault(r.object_id, {"words": {}, "fields": set(), "name": "", "description": ""})
        for q in qwords:
            quality = word_quality(q, r.word)
            if quality > h["words"].get(q, 0):
                h["words"][q] = quality
        h["fields"].add(r.field)
        if r.field == "name" and r.snippet:
            h["name"] = r.snippet
        if r.field == "description" and r.snippet:
            h["description"] = r.snippet
    return out

