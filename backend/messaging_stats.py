"""Stats messagerie calculées sur les lignes réelles (à monter sur le routeur)."""
from datetime import datetime, timezone

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.conversation import Conversation, MessagingMessage


def shop_messaging_stats(db: Session, seller_id: str) -> dict:
    convs = db.query(Conversation).filter(Conversation.seller_id == seller_id).all()
    ids = [c.id for c in convs]
    total = len(convs)
    unread = sum(c.unread_seller or 0 for c in convs)
    pending = sum(1 for c in convs if (c.unread_seller or 0) > 0 and c.status == "active")
    by_ai = sum(1 for c in convs if c.mode == "auto" and c.status == "active")
    by_human = sum(1 for c in convs if c.mode == "human" and c.status == "active")
    received = 0
    if ids:
        received = (
            db.query(func.count(MessagingMessage.id))
            .filter(
                MessagingMessage.conversation_id.in_(ids),
                MessagingMessage.sender_role == "buyer",
            )
            .scalar()
            or 0
        )
    delays = []
    if ids:
        rows = (
            db.query(MessagingMessage)
            .filter(MessagingMessage.conversation_id.in_(ids))
            .order_by(MessagingMessage.conversation_id, MessagingMessage.created_at)
            .all()
        )
        by_conv: dict = {}
        for m in rows:
            by_conv.setdefault(m.conversation_id, []).append(m)
        for seq in by_conv.values():
            waiting = None
            for m in seq:
                if m.sender_role == "buyer" and waiting is None:
                    waiting = m.created_at
                elif waiting and m.sender_role in ("seller", "ai") and m.created_at:
                    delta = (m.created_at - waiting).total_seconds()
                    if delta >= 0:
                        delays.append(delta)
                    waiting = None
    avg = round(sum(delays) / len(delays), 1) if delays else None
    return {
        "conversations": total,
        "messages_received": int(received),
        "unread_seller": int(unread),
        "pending": pending,
        "handled_by_chatbot": by_ai,
        "handled_by_seller": by_human,
        "avg_first_reply_seconds": avg,
        "computed_at": datetime.now(timezone.utc).isoformat(),
    }
