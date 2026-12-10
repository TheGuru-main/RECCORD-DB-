"""Notifications: write the feed item, then deliver a phone push to each subscribed device."""

from __future__ import annotations

import json
import logging

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.notify_rules import render
from app.models.notifications import Notification, PushSubscription

log = logging.getLogger("notifications")

DEFAULT_LINKS = {
    "commit": "/pages/grid.html",
    "form_response": "/pages/polls.html",
    "message": "/pages/e-voting/host-inbox.html",
}


def _push(sub: PushSubscription, payload: dict, db: Session) -> None:
    if not settings.vapid_private_key:
        return
    try:
        from pywebpush import WebPushException, webpush
        webpush(
            subscription_info={"endpoint": sub.endpoint, "keys": {"p256dh": sub.p256dh, "auth": sub.auth}},
            data=json.dumps(payload),
            vapid_private_key=settings.vapid_private_key,
            vapid_claims={"sub": settings.vapid_subject},
        )
    except WebPushException as exc:
        status = getattr(getattr(exc, "response", None), "status_code", None)
        if status in (404, 410):
            db.delete(sub)  # the device unsubscribed; stop sending to it
        log.warning("push failed: %s", exc)
    except Exception as exc:  # delivery must never break the action that caused it
        log.warning("push error: %s", exc)


def notify(db: Session, *, recipients: list[str], kind: str, params: dict,
           link: str | None = None, overrides: dict | None = None) -> None:
    title, body = render(kind, params, overrides)
    target = link or DEFAULT_LINKS.get(kind, "/pages/notifications.html")
    for key in sorted({r for r in recipients if r}):
        db.add(Notification(recipient_key=key, kind=kind, title=title, body=body, link=target))
        subs = db.scalars(select(PushSubscription).where(PushSubscription.recipient_key == key)).all()
        for sub in subs:
            _push(sub, {"title": title, "body": body, "url": target, "tag": kind}, db)
