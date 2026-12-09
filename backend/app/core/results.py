"""Results release rule.

Counts stay hidden until the release time. When the host closes an election, the
release time is the close time plus the host's countdown. Without a release time,
results release when the election is closed or its end time has passed.
"""

from __future__ import annotations

from datetime import datetime, timezone


class ResultsNotReleased(ValueError):
    """Raised when results are requested before they are released."""


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo is not None else value.replace(tzinfo=timezone.utc)


def is_results_released(
    status: str | None,
    ends_at: datetime | None,
    now: datetime | None = None,
    release_at: datetime | None = None,
) -> bool:
    now = now or datetime.now(timezone.utc)
    if release_at is not None:
        return now >= _aware(release_at)
    if (status or "") == "closed":
        return True
    if ends_at is None:
        return False
    return now >= _aware(ends_at)
