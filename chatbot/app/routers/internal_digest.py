"""
API interne : agrégat messages 24 h pour digest e-mail backend.

  GET /api/internal/messaging-digest?since_hours=24
  Header: X-Internal-Secret
"""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List

from fastapi import APIRouter, Header, HTTPException, Query
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models.conversation import Conversation, MessagingMessage
from fastapi import Depends

router = APIRouter(prefix="/api/internal", tags=["internal"])


def _secret_ok(x_internal_secret: str = Header(None, alias="X-Internal-Secret")) -> bool:
    expected = (
        getattr(settings, "INTERNAL_SECRET", None)
        or getattr(settings, "CRON_SECRET", None)
        or ""
    ).strip()
    if not expected or x_internal_secret != expected:
        raise HTTPException(401, "Unauthorized")
    return True


@router.get("/messaging-digest")
def messaging_digest(
    since_hours: int = Query(24, ge=1, le=168),
    _: bool = Depends(_secret_ok),
    db: Session = Depends(get_db),
):
    since = datetime.now(timezone.utc) - timedelta(hours=since_hours)

    msgs: List[MessagingMessage] = (
        db.query(MessagingMessage)
        .filter(
            MessagingMessage.created_at >= since,
            MessagingMessage.sender_role.in_(["buyer", "seller"]),
        )
        .order_by(MessagingMessage.created_at.asc())
        .limit(5000)
        .all()
    )
    if not msgs:
        return {"digests": [], "since_hours": since_hours}

    conv_ids = {m.conversation_id for m in msgs}
    convs = {
        c.id: c
        for c in db.query(Conversation).filter(Conversation.id.in_(list(conv_ids))).all()
    }

    # user_id -> as_role -> conv_id -> aggregate
    # Recipient = the other party
    buckets: Dict[str, Dict[str, Dict[str, Any]]] = defaultdict(lambda: defaultdict(dict))

    for m in msgs:
        conv = convs.get(m.conversation_id)
        if not conv:
            continue
        if m.sender_role == "buyer":
            recipient_id = conv.seller_id
            as_role = "seller"
        else:
            recipient_id = conv.buyer_id
            as_role = "buyer"
        if not recipient_id:
            continue

        key = conv.id
        slot = buckets[recipient_id][as_role]
        if key not in slot:
            slot[key] = {
                "shop_name": conv.shop_name or "Boutique",
                "product_name": conv.product_name or m.product_name,
                "peer_role": m.sender_role,
                "count": 0,
                "preview": "",
            }
        slot[key]["count"] += 1
        slot[key]["preview"] = (m.content or "")[:160]
        if m.product_name:
            slot[key]["product_name"] = m.product_name

    digests = []
    for user_id, roles in buckets.items():
        for as_role, conv_map in roles.items():
            digests.append(
                {
                    "user_id": user_id,
                    "as_role": as_role,
                    "conversations": list(conv_map.values()),
                }
            )

    return {"digests": digests, "since_hours": since_hours, "messages_scanned": len(msgs)}
