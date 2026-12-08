"""Results release rule: counts stay hidden until the election is closed or its end time has passed."""

from __future__ import annotations

from datetime import datetime, timezone


class ResultsNotReleased(ValueError):
    """Raised when results are requested before the election closes."""


def is_results_released(status: str | None, ends_at: datetime | None, now: datetime | None = None) -> bool:
    if (status or "") == "closed":
        return True
    if ends_at is None:
        return False
    now = now or datetime.now(timezone.utc)
    if ends_at.tzinfo is None:
        ends_at = ends_at.replace(tzinfo=timezone.utc)
    return now >= ends_at
