"""
Cron digest messagerie → e-mail (toutes les 24 h).

  POST /api/cron/messaging-digest
  Header: X-Cron-Secret: <CRON_SECRET>

Vercel Cron ou service externe appelle cette route une fois / jour.
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List

import httpx
from fastapi import APIRouter, Depends, Header, HTTPException
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models.user import User
from app.services.notifications import send_messaging_digest_email

logger = logging.getLogger("exprex.cron")
router = APIRouter(prefix="/api/cron", tags=["cron"])


def _check_cron(x_cron_secret: str = Header(None, alias="X-Cron-Secret")):
    expected = (getattr(settings, "CRON_SECRET", None) or "").strip()
    if not expected or x_cron_secret != expected:
        raise HTTPException(401, "Cron non autorisé")
    return True


@router.post("/messaging-digest")
async def messaging_digest(
    _: bool = Depends(_check_cron),
    db: Session = Depends(get_db),
):
    chatbot_url = (getattr(settings, "CHATBOT_URL", None) or "").rstrip("/")
    internal = (getattr(settings, "CHATBOT_INTERNAL_SECRET", None) or getattr(settings, "CRON_SECRET", "") or "").strip()
    if not chatbot_url:
        raise HTTPException(500, "CHATBOT_URL non configuré")

    since = (datetime.now(timezone.utc) - timedelta(hours=24)).isoformat()
    try:
        async with httpx.AsyncClient(timeout=60.0) as client:
            r = await client.get(
                f"{chatbot_url}/api/internal/messaging-digest",
                params={"since_hours": 24},
                headers={"X-Internal-Secret": internal},
            )
        if r.status_code >= 400:
            logger.error("digest chatbot %s: %s", r.status_code, r.text[:300])
            raise HTTPException(502, "Impossible de lire la messagerie")
        payload = r.json()
    except HTTPException:
        raise
    except Exception as e:
        logger.exception("digest fetch: %s", e)
        raise HTTPException(502, str(e))

    digests: List[Dict[str, Any]] = payload.get("digests") or []
    sent = 0
    skipped = 0

    for d in digests:
        user_id = d.get("user_id")
        if not user_id:
            skipped += 1
            continue
        user = db.query(User).filter(User.id == user_id).first()
        if not user or not user.email:
            skipped += 1
            continue
        # optionnel : uniquement comptes vérifiés
        if hasattr(user, "email_verified") and not user.email_verified:
            skipped += 1
            continue
        items = d.get("conversations") or []
        if not items:
            skipped += 1
            continue
        name = f"{user.first_name or ''} {user.last_name or ''}".strip() or user.username
        role_label = "vendeur" if d.get("as_role") == "seller" else "acheteur"
        ok = send_messaging_digest_email(
            to=user.email,
            display_name=name,
            role_label=role_label,
            items=items,
        )
        if ok:
            sent += 1
        else:
            skipped += 1

    return {
        "ok": True,
        "digests_in": len(digests),
        "emails_sent": sent,
        "skipped": skipped,
        "since": since,
    }


@router.post("/order-notify")
async def order_notify_test(
    data: dict,
    _: bool = Depends(_check_cron),
):
    """
    Envoi manuel / webhook commande.
    Body: { to, order_ref, status, product_name?, amount?, buyer_name? }
    """
    from app.services.notifications import send_order_notification_email

    to = (data.get("to") or "").strip()
    if not to:
        raise HTTPException(400, "to requis")
    ok = send_order_notification_email(
        to=to,
        order_ref=str(data.get("order_ref") or "N/A"),
        status=str(data.get("status") or "mise à jour"),
        product_name=data.get("product_name"),
        amount=data.get("amount"),
        buyer_name=data.get("buyer_name"),
    )
    if not ok:
        raise HTTPException(502, "Échec envoi e-mail")
    return {"ok": True}
