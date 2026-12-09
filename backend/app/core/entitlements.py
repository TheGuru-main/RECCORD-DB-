"""Entitlements: what each plan may use, counted over a rolling 7-day window. Pure rules."""

from __future__ import annotations

from typing import Any

WINDOW_DAYS = 7
FEATURES = ("poll", "survey", "image", "video", "voice", "export")

PLAN_LIMITS: dict[str, dict[str, int]] = {
    "free": {"poll": 3, "survey": 3, "image": 20, "video": 0, "voice": 0, "export": 5},
    "premium": {"poll": 50, "survey": 50, "image": 500, "video": 20, "voice": 60, "export": 100},
}


class EntitlementError(ValueError):
    """Raised when a feature is used past its plan limit."""


def limit_for(plan: str, feature: str) -> int:
    if feature not in FEATURES:
        raise EntitlementError(f"unknown feature: {feature}")
    limits = PLAN_LIMITS.get(plan, PLAN_LIMITS["free"])
    return limits[feature]


def decide(plan: str, feature: str, used_in_window: int) -> dict[str, Any]:
    limit = limit_for(plan, feature)
    remaining = max(0, limit - used_in_window)
    return {
        "feature": feature,
        "plan": plan if plan in PLAN_LIMITS else "free",
        "limit": limit,
        "used": used_in_window,
        "remaining": remaining,
        "allowed": limit > 0 and used_in_window < limit,
    }
