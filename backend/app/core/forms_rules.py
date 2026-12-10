"""Polls and surveys: validation, answer checks, and link rules. Pure logic."""

from __future__ import annotations

import hashlib
import re
from datetime import datetime, timezone

KINDS = ("poll", "survey")
QTYPES = ("single", "text", "scale")
USERNAME_RE = re.compile(r"^[A-Za-z0-9._]{3,32}$")
TITLE_MAX = 200
PROMPT_MAX = 300
TEXT_MAX = 500
MAX_QUESTIONS = 30
MAX_OPTIONS = 10


class FormRuleError(ValueError):
    """Raised when a form, response or link breaks a rule."""


def validate_kind(kind: str) -> str:
    if kind not in KINDS:
        raise FormRuleError("kind must be poll or survey")
    return kind


def validate_title(title: str | None) -> str:
    cleaned = " ".join((title or "").split())
    if not cleaned:
        raise FormRuleError("title must not be empty")
    if len(cleaned) > TITLE_MAX:
        raise FormRuleError(f"title must be at most {TITLE_MAX} characters")
    return cleaned


def validate_username(username: str | None) -> str:
    cleaned = (username or "").strip()
    if not USERNAME_RE.match(cleaned):
        raise FormRuleError("username must be 3 to 32 letters, digits, dots or underscores")
    return cleaned


def validate_questions(questions: list) -> list[dict]:
    if not questions or len(questions) > MAX_QUESTIONS:
        raise FormRuleError(f"a form needs 1 to {MAX_QUESTIONS} questions")
    cleaned = []
    for q in questions:
        prompt = " ".join(str(q.get("prompt") or "").split())
        if not prompt or len(prompt) > PROMPT_MAX:
            raise FormRuleError(f"each question needs a prompt of at most {PROMPT_MAX} characters")
        qtype = q.get("qtype", "text")
        if qtype not in QTYPES:
            raise FormRuleError("question type must be single, text or scale")
        options = [str(o).strip() for o in (q.get("options") or []) if str(o).strip()]
        if qtype == "single":
            if len(options) < 2 or len(options) > MAX_OPTIONS:
                raise FormRuleError(f"a choice question needs 2 to {MAX_OPTIONS} options")
        else:
            options = []
        cleaned.append({"prompt": prompt, "qtype": qtype, "options": options,
                        "required": bool(q.get("required", False))})
    return cleaned


def validate_answers(questions: list[dict], answers: dict | None) -> dict[str, object]:
    answers = answers or {}
    out: dict[str, object] = {}
    for i, q in enumerate(questions):
        key = str(i)
        value = answers.get(key)
        if value in (None, "", []):
            if q["required"]:
                raise FormRuleError(f"question {i + 1} is required")
            continue
        if q["qtype"] == "single":
            if str(value) not in q["options"]:
                raise FormRuleError(f"question {i + 1}: choose one of the options")
            out[key] = str(value)
        elif q["qtype"] == "scale":
            try:
                number = int(value)
            except (TypeError, ValueError):
                raise FormRuleError(f"question {i + 1}: scale answers are 1 to 5") from None
            if number < 1 or number > 5:
                raise FormRuleError(f"question {i + 1}: scale answers are 1 to 5")
            out[key] = number
        else:
            text = str(value).strip()
            if len(text) > TEXT_MAX:
                raise FormRuleError(f"question {i + 1}: answers are at most {TEXT_MAX} characters")
            out[key] = text
    return out


def hash_token(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def link_open(revoked: bool, expires_at: datetime | None, max_responses: int | None,
              response_count: int, now: datetime) -> bool:
    if revoked:
        return False
    if expires_at is not None:
        expiry = expires_at if expires_at.tzinfo is not None else expires_at.replace(tzinfo=timezone.utc)
        if now >= expiry:
            return False
    if max_responses is not None and response_count >= max_responses:
        return False
    return True
