"""Notifications API: the feed, read marks, and phone push subscriptions."""

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.authentication import AuthenticatedPrincipal, get_current_principal
from app.core.config import settings
from app.core.database import get_db
from app.models.notifications import Notification, PushSubscription
from app.services.entitlement_service import account_key

router = APIRouter(tags=["notifications"])


class PushKeys(BaseModel):
    endpoint: str
    keys: dict


def personal_key(principal: AuthenticatedPrincipal) -> str:
    """Each person has their own feed. Workers and admins keep separate feeds."""
    if principal.user is not None:
        return f"user:{principal.user.id}"
    return account_key(principal)


@router.get("/notifications")
def list_notifications(principal: AuthenticatedPrincipal = Depends(get_current_principal),
                       db: Session = Depends(get_db)):
    key = personal_key(principal)
    rows = db.scalars(select(Notification).where(Notification.recipient_key == key)
                      .order_by(Notification.created_at.desc()).limit(50)).all()
    return {"items": [{"id": str(n.id), "kind": n.kind, "title": n.title, "body": n.body,
                       "link": n.link, "created_at": n.created_at.isoformat(),
                       "read": n.read_at is not None} for n in rows]}


@router.get("/notifications/unread-count")
def unread_count(principal: AuthenticatedPrincipal = Depends(get_current_principal),
                 db: Session = Depends(get_db)):
    key = personal_key(principal)
    count = db.scalar(select(func.count(Notification.id)).where(
        Notification.recipient_key == key, Notification.read_at.is_(None))) or 0
    return {"unread": count}


@router.post("/notifications/read-all")
def read_all(principal: AuthenticatedPrincipal = Depends(get_current_principal), db: Session = Depends(get_db)):
    key = personal_key(principal)
    db.execute(update(Notification).where(Notification.recipient_key == key, Notification.read_at.is_(None))
               .values(read_at=datetime.now(timezone.utc)))
    db.commit()
    return {"status": "read"}


@router.get("/push/key")
def push_key():
    return {"public_key": settings.vapid_public_key, "enabled": bool(settings.vapid_private_key)}


@router.post("/push/subscribe", status_code=201)
def subscribe(payload: PushKeys, principal: AuthenticatedPrincipal = Depends(get_current_principal),
              db: Session = Depends(get_db)):
    if not settings.vapid_private_key:
        raise HTTPException(status_code=503, detail="phone notifications are not configured yet")
    key = personal_key(principal)
    p256dh, auth = payload.keys.get("p256dh"), payload.keys.get("auth")
    if not payload.endpoint or not p256dh or not auth:
        raise HTTPException(status_code=400, detail="subscription is incomplete")
    existing = db.scalar(select(PushSubscription).where(PushSubscription.endpoint == payload.endpoint))
    if existing is not None:
        existing.recipient_key, existing.p256dh, existing.auth = key, p256dh, auth
    else:
        db.add(PushSubscription(recipient_key=key, endpoint=payload.endpoint, p256dh=p256dh, auth=auth))
    db.commit()
    return {"status": "subscribed"}


@router.post("/push/unsubscribe")
def unsubscribe(payload: PushKeys, principal: AuthenticatedPrincipal = Depends(get_current_principal),
                db: Session = Depends(get_db)):
    sub = db.scalar(select(PushSubscription).where(PushSubscription.endpoint == payload.endpoint))
    if sub is not None:
        db.delete(sub)
        db.commit()
    return {"status": "unsubscribed"}
