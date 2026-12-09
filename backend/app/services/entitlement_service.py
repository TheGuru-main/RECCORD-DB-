"""Entitlement service: counts feature use per account and refuses past the plan limit."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.entitlements import FEATURES, WINDOW_DAYS, EntitlementError, decide
from app.models.entitlements import AccountPlan, EntitlementUsage


def account_key(principal) -> str:
    """Workers count against their organisation. Hosts count against their phone."""
    if principal.account_type == "regular" and principal.user is not None:
        return f"user:{principal.user.id}"
    if principal.account_type in ("organisation", "worker") and principal.organisation is not None:
        return f"org:{principal.organisation.id}"
    if principal.account_type == "host" and principal.host_phone:
        return f"host:{principal.host_phone}"
    raise EntitlementError("this account has no entitlements")


def current_plan(db: Session, key: str) -> str:
    row = db.get(AccountPlan, key)
    return row.plan if row is not None else "free"


def used_in_window(db: Session, key: str, feature: str, now: datetime) -> int:
    since = now - timedelta(days=WINDOW_DAYS)
    return db.scalar(
        select(func.count(EntitlementUsage.id)).where(
            EntitlementUsage.account_key == key,
            EntitlementUsage.feature == feature,
            EntitlementUsage.created_at >= since,
        )
    ) or 0


def consume(db: Session, key: str, feature: str, now: datetime | None = None) -> dict:
    """Count one use of a feature. Raises EntitlementError if the plan limit is reached."""
    now = now or datetime.now(timezone.utc)
    plan = current_plan(db, key)
    decision = decide(plan, feature, used_in_window(db, key, feature, now))
    if not decision["allowed"]:
        if decision["limit"] == 0:
            raise EntitlementError(f"{feature} is a premium feature")
        raise EntitlementError(f"{feature} limit reached for this week on the {decision['plan']} plan")
    db.add(EntitlementUsage(account_key=key, feature=feature, created_at=now))
    return decide(plan, feature, decision["used"] + 1)


def status(db: Session, key: str) -> dict:
    now = datetime.now(timezone.utc)
    plan = current_plan(db, key)
    return {
        "plan": plan,
        "window_days": WINDOW_DAYS,
        "features": [decide(plan, f, used_in_window(db, key, f, now)) for f in FEATURES],
    }
