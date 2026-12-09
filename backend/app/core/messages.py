"""Voter-to-host messages: length and per-voter limit. Pure rules."""

from __future__ import annotations

MESSAGE_MAX_LENGTH = 500
MESSAGE_LIMIT_PER_VOTER = 5


def validate_message(text: str | None) -> str:
    cleaned = " ".join(str(text or "").split())
    if not cleaned:
        raise ValueError("message must not be empty")
    if len(cleaned) > MESSAGE_MAX_LENGTH:
        raise ValueError(f"message must be at most {MESSAGE_MAX_LENGTH} characters")
    return cleaned
