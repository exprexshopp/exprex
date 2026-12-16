"""Notifications e-mail groupées. Un mail par conversation et par fenêtre, pas par message.

Brancher `notify_seller_grouped` après commit d'un message buyer,
et `build_daily_digest` sur le cron Brevo existant.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Callable, Iterable, Optional


def should_send_now(
    last_sent_at: Optional[datetime],
    now: Optional[datetime] = None,
    window_minutes: int = 15,
) -> bool:
    now = now or datetime.now(timezone.utc)
    if last_sent_at is None:
        return True
    if last_sent_at.tzinfo is None:
        last_sent_at = last_sent_at.replace(tzinfo=timezone.utc)
    return now - last_sent_at >= timedelta(minutes=window_minutes)


def notify_seller_grouped(
    *,
    send_email: Callable[[str, str, str], None],
    seller_email: str,
    shop_name: str,
    conversation_id: str,
    conversation_url: str,
    new_messages: Iterable[str],
    last_sent_at: Optional[datetime],
) -> bool:
    texts = [t.strip() for t in new_messages if t and t.strip()]
    if not texts or not seller_email:
        return False
    if not should_send_now(last_sent_at):
        return False
    body = (
        f"Boutique {shop_name}\n"
        f"{len(texts)} nouveau(x) message(s) dans la même conversation :\n\n"
        + "\n".join(f"- {t[:300]}" for t in texts[:8])
        + f"\n\nOuvrir : {conversation_url}"
    )
    send_email(seller_email, f"Nouveau message — {shop_name}", body)
    return True


def build_daily_digest(
    *, shop_name: str, stats: dict, pending_links: list
) -> str:
    lines = [
        f"Récapitulatif {shop_name}",
        f"Conversations : {stats.get('conversations', 0)}",
        f"Messages reçus : {stats.get('messages_received', 0)}",
        f"En attente : {stats.get('pending', 0)}",
        f"Non lues (vendeur) : {stats.get('unread_seller', 0)}",
        f"Prises en charge chatbot : {stats.get('handled_by_chatbot', 0)}",
        f"Prises en charge vendeur : {stats.get('handled_by_seller', 0)}",
    ]
    if stats.get("avg_first_reply_seconds") is not None:
        lines.append(
            f"Délai moyen de première réponse : {stats['avg_first_reply_seconds']} s"
        )
    if pending_links:
        lines.append("")
        lines.append("Conversations à traiter :")
        for title, url in pending_links[:20]:
            lines.append(f"- {title} — {url}")
    return "\n".join(lines)
