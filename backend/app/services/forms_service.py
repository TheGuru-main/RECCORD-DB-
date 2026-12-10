"""Polls and surveys: create a form (counted against the plan), share it, take responses, show results."""

from __future__ import annotations

import secrets
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.forms_rules import (
    FormRuleError, hash_token, link_open, validate_answers, validate_kind,
    validate_questions, validate_title, validate_username,
)
from app.models.forms import Form, FormLink, FormQuestion, FormResponse
from app.services.entitlement_service import consume


def create_form(db: Session, *, owner_key: str, kind: str, title: str, description: str,
                questions: list, closes_at: datetime | None) -> Form:
    kind = validate_kind(kind)
    title = validate_title(title)
    cleaned = validate_questions(questions)
    consume(db, owner_key, kind)  # counts against the plan; raises when the limit is reached
    form = Form(owner_key=owner_key, kind=kind, title=title,
                description=(description or "").strip()[:2000], status="open", closes_at=closes_at)
    db.add(form)
    db.flush()
    for i, q in enumerate(cleaned):
        db.add(FormQuestion(form_id=form.id, position=i, prompt=q["prompt"], qtype=q["qtype"],
                            options=q["options"], required=q["required"]))
    return form


def owned_form(db: Session, form_id, owner_key: str) -> Form:
    form = db.get(Form, form_id)
    if form is None or form.owner_key != owner_key:
        raise FormRuleError("form not found")
    return form


def questions_for(db: Session, form: Form) -> list[FormQuestion]:
    return list(db.scalars(select(FormQuestion).where(FormQuestion.form_id == form.id)
                           .order_by(FormQuestion.position)).all())


def create_link(db: Session, *, form: Form, label: str, expires_at, max_responses) -> str:
    raw = secrets.token_urlsafe(24)
    db.add(FormLink(form_id=form.id, token_hash=hash_token(raw), label=(label or "Link").strip()[:60],
                    expires_at=expires_at, max_responses=max_responses))
    return raw


def _link_for_token(db: Session, token: str, *, lock: bool = False) -> FormLink:
    stmt = select(FormLink).where(FormLink.token_hash == hash_token(token))
    if lock:
        stmt = stmt.with_for_update()
    link = db.scalar(stmt)
    if link is None:
        raise FormRuleError("this link is not valid")
    return link


def public_form(db: Session, token: str) -> dict:
    link = _link_for_token(db, token)
    form = db.get(Form, link.form_id)
    now = datetime.now(timezone.utc)
    if form is None or form.status != "open" or not link_open(link.revoked, link.expires_at,
                                                              link.max_responses, link.response_count, now):
        raise FormRuleError("this form is closed")
    return {
        "kind": form.kind,
        "title": form.title,
        "description": form.description,
        "questions": [{"prompt": q.prompt, "qtype": q.qtype, "options": q.options, "required": q.required}
                      for q in questions_for(db, form)],
    }


def respond(db: Session, *, token: str, username: str, answers: dict) -> None:
    link = _link_for_token(db, token, lock=True)
    form = db.get(Form, link.form_id)
    now = datetime.now(timezone.utc)
    if form is None or form.status != "open" or not link_open(link.revoked, link.expires_at,
                                                              link.max_responses, link.response_count, now):
        raise FormRuleError("this form is closed")
    username = validate_username(username)
    questions = [{"prompt": q.prompt, "qtype": q.qtype, "options": q.options, "required": q.required}
                 for q in questions_for(db, form)]
    clean = validate_answers(questions, answers)
    taken = db.scalar(select(FormResponse.id).where(FormResponse.form_id == form.id,
                                                    FormResponse.username == username))
    if taken is not None:
        raise FormRuleError("this username has already responded to this form")
    db.add(FormResponse(form_id=form.id, link_id=link.id, username=username, answers=clean))
    link.response_count += 1
    return form


def results(db: Session, form: Form) -> dict:
    responses = list(db.scalars(select(FormResponse).where(FormResponse.form_id == form.id)).all())
    out = []
    for i, q in enumerate(questions_for(db, form)):
        key = str(i)
        if q.qtype == "single":
            counts = {opt: 0 for opt in q.options}
            for r in responses:
                value = r.answers.get(key)
                if value in counts:
                    counts[value] += 1
            out.append({"prompt": q.prompt, "qtype": q.qtype, "counts": counts})
        elif q.qtype == "scale":
            values = [r.answers[key] for r in responses if key in r.answers]
            out.append({"prompt": q.prompt, "qtype": q.qtype,
                        "average": round(sum(values) / len(values), 2) if values else None,
                        "count": len(values)})
        else:
            texts = [r.answers[key] for r in responses if key in r.answers and r.answers[key]]
            out.append({"prompt": q.prompt, "qtype": q.qtype, "answers": texts[:200]})
    return {"title": form.title, "kind": form.kind, "status": form.status,
            "responses": len(responses), "questions": out}
