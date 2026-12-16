import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))

from email_digest import build_daily_digest, notify_seller_grouped, should_send_now


def test_groups_and_skips_repeat():
    sent = []

    def send(to, subject, body):
        sent.append((to, subject, body))

    now = datetime.now(timezone.utc)
    assert should_send_now(now - timedelta(minutes=5), now, window_minutes=15) is False
    ok = notify_seller_grouped(
        send_email=send,
        seller_email="a@exprex.test",
        shop_name="Shop",
        conversation_id="c1",
        conversation_url="https://exprex.example/m/c1",
        new_messages=["bonjour", "le prix ?"],
        last_sent_at=now - timedelta(minutes=5),
    )
    assert ok is False and sent == []
    ok = notify_seller_grouped(
        send_email=send,
        seller_email="a@exprex.test",
        shop_name="Shop",
        conversation_id="c1",
        conversation_url="https://exprex.example/m/c1",
        new_messages=["bonjour", "le prix ?"],
        last_sent_at=None,
    )
    assert ok is True
    assert "c1" in sent[0][2]
    assert "bonjour" in sent[0][2] and "le prix" in sent[0][2]


def test_digest_uses_real_fields_only():
    text = build_daily_digest(
        shop_name="Shop",
        stats={
            "conversations": 2,
            "messages_received": 4,
            "pending": 1,
            "unread_seller": 1,
            "handled_by_chatbot": 1,
            "handled_by_seller": 1,
            "avg_first_reply_seconds": 12.0,
        },
        pending_links=[("Client A", "https://exprex.example/m/c1")],
    )
    assert "Conversations : 2" in text
    assert "https://exprex.example/m/c1" in text
