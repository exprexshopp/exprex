"""
Messagerie native Exprex — acheteur ↔ vendeur + chatbot IA optionnel.
Polling + Postgres (pas de WebSocket requis).
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from sqlalchemy import or_, and_

from app.config import settings
from app.database import get_db
from app.deps import get_current_user, CurrentUser
from app.models.conversation import Conversation, MessagingMessage, SellerChatConfig
from app.schemas.messaging import (
    ConversationCreate,
    ConversationOut,
    ConversationUpdate,
    ConversationListOut,
    MessageCreate,
    MessageOut,
    SellerChatConfigIn,
    SellerChatConfigOut,
)
from app.utils.ids import new_id
from app.services.llm import generate_reply  # réutilise le LLM existant si possible

import json

def _product_key(product_id=None, product_slug=None, product_name=None):
    return (product_id or product_slug or product_name or "").strip().lower()


def _apply_product_to_conv(conv, *, product_id=None, product_slug=None, product_name=None, product_price=None, product_image=None):
    """Met à jour le contexte produit courant. Retourne True si le produit a changé."""
    new_key = _product_key(product_id, product_slug, product_name)
    if not new_key:
        return False
    old_key = _product_key(conv.product_id, conv.product_slug, conv.product_name)
    changed = bool(old_key and new_key and old_key != new_key) or (not old_key and new_key)
    if product_id:
        conv.product_id = product_id
    if product_slug:
        conv.product_slug = product_slug
    if product_name:
        conv.product_name = product_name
    if product_price is not None:
        conv.product_price = product_price
    if product_image:
        conv.product_image = product_image
    return changed and bool(old_key and old_key != new_key)


def _system_product_message(db, conv, *, product_id=None, product_slug=None, product_name=None, product_price=None, product_image=None):
    """Insère un séparateur système « À propos de … »."""
    name = product_name or product_slug or "un produit"
    price_txt = ""
    if product_price is not None:
        try:
            price_txt = f" · {float(product_price):,.0f} FCFA".replace(",", " ")
        except (TypeError, ValueError):
            price_txt = ""
    content = f"À propos de : {name}{price_txt}"
    rich = {
        "type": "product_context",
        "product_id": product_id,
        "product_slug": product_slug,
        "product_name": product_name,
        "product_price": product_price,
        "product_image": product_image,
    }
    msg = MessagingMessage(
        id=new_id("msg_"),
        conversation_id=conv.id,
        sender_role="system",
        sender_id=None,
        content=content,
        rich_json=json.dumps(rich, ensure_ascii=False),
        product_id=product_id,
        product_slug=product_slug,
        product_name=product_name,
        product_price=product_price,
        product_image=product_image,
        is_ai=False,
        is_read_by_buyer=True,
        is_read_by_seller=True,
    )
    db.add(msg)
    return msg




router = APIRouter(prefix="/messaging", tags=["messaging"])


def _conv_out(c: Conversation) -> ConversationOut:
    return ConversationOut.model_validate(c)


def _msg_out(m: MessagingMessage) -> MessageOut:
    return MessageOut.model_validate(m)


# ---------------------------------------------------------------------------
# Conversations
# ---------------------------------------------------------------------------

@router.post("/conversations", response_model=ConversationOut)
def get_or_create_conversation(
    payload: ConversationCreate,
    user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Identifie acheteur (user courant) + vendeur/shop.
    Réutilise la conversation existante ou en crée une nouvelle.
    Une conversation par paire acheteur–vendeur (PDF).
    """
    buyer_id = user.id

    existing = (
        db.query(Conversation)
        .filter(
            Conversation.buyer_id == buyer_id,
            Conversation.shop_id == payload.shop_id,
            Conversation.status == "active",
        )
        .order_by(Conversation.updated_at.desc())
        .first()
    )
    if existing:
        # Changement de produit → séparateur système + MAJ contexte
        if payload.product_id or payload.product_slug or payload.product_name:
            changed = _apply_product_to_conv(
                existing,
                product_id=payload.product_id,
                product_slug=payload.product_slug,
                product_name=payload.product_name,
                product_price=getattr(payload, "product_price", None),
                product_image=getattr(payload, "product_image", None),
            )
            if changed:
                _system_product_message(
                    db,
                    existing,
                    product_id=payload.product_id or existing.product_id,
                    product_slug=payload.product_slug or existing.product_slug,
                    product_name=payload.product_name or existing.product_name,
                    product_price=getattr(payload, "product_price", None) or existing.product_price,
                    product_image=getattr(payload, "product_image", None) or existing.product_image,
                )
            db.commit()
            db.refresh(existing)
        return _conv_out(existing)

    conv = Conversation(
        id=new_id("conv_"),
        buyer_id=buyer_id,
        seller_id=payload.seller_id,
        shop_id=payload.shop_id,
        shop_slug=payload.shop_slug,
        shop_name=payload.shop_name,
        product_id=payload.product_id,
        product_slug=payload.product_slug,
        product_name=payload.product_name,
        product_price=getattr(payload, "product_price", None),
        product_image=getattr(payload, "product_image", None),
        status="active",
        mode="auto",
    )
    db.add(conv)
    db.commit()
    db.refresh(conv)

    # Séparateur produit initial
    if payload.product_id or payload.product_slug or payload.product_name:
        _system_product_message(
            db,
            conv,
            product_id=payload.product_id,
            product_slug=payload.product_slug,
            product_name=payload.product_name,
            product_price=getattr(payload, "product_price", None),
            product_image=getattr(payload, "product_image", None),
        )
        db.commit()

    # Message d'accueil si config vendeur activée
    config = (
        db.query(SellerChatConfig)
        .filter(SellerChatConfig.shop_id == payload.shop_id, SellerChatConfig.enabled == True)  # noqa: E712
        .first()
    )
    if config and config.welcome_message:
        welcome = MessagingMessage(
            id=new_id("msg_"),
            conversation_id=conv.id,
            sender_role="ai",
            sender_id=None,
            content=config.welcome_message,
            is_ai=True,
            product_id=payload.product_id,
            product_slug=payload.product_slug,
            product_name=payload.product_name,
            product_price=getattr(payload, "product_price", None),
            product_image=getattr(payload, "product_image", None),
            is_read_by_buyer=False,
            is_read_by_seller=True,
        )
        db.add(welcome)
        conv.last_message_preview = config.welcome_message[:200]
        conv.last_message_at = datetime.now(timezone.utc)
        conv.last_message_by = "ai"
        conv.unread_buyer = 1
        db.commit()
        db.refresh(conv)

    return _conv_out(conv)


@router.get("/conversations", response_model=ConversationListOut)
def list_conversations(
    role: str = Query("buyer", description="buyer | seller"),
    status: Optional[str] = Query(None, description="active | archived"),
    mode: Optional[str] = Query(None, description="auto | human"),
    filter: Optional[str] = Query(None, description="all | unread | pending | ia | human | archived"),
    user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Liste les conversations de l'utilisateur (acheteur ou vendeur) avec filtres PDF."""
    q = db.query(Conversation)

    if role == "seller":
        q = q.filter(Conversation.seller_id == user.id)
    else:
        q = q.filter(Conversation.buyer_id == user.id)

    # Filtres
    if filter == "archived" or status == "archived":
        q = q.filter(Conversation.status == "archived")
    elif filter == "unread":
        if role == "seller":
            q = q.filter(Conversation.unread_seller > 0)
        else:
            q = q.filter(Conversation.unread_buyer > 0)
    elif filter == "ia":
        q = q.filter(Conversation.mode == "auto", Conversation.status == "active")
    elif filter == "human":
        q = q.filter(Conversation.mode == "human", Conversation.status == "active")
    elif filter == "pending":
        # Conversations avec messages non lus côté vendeur
        q = q.filter(Conversation.unread_seller > 0, Conversation.status == "active")
    else:
        if status:
            q = q.filter(Conversation.status == status)
        else:
            q = q.filter(Conversation.status == "active")

    if mode:
        q = q.filter(Conversation.mode == mode)

    q = q.order_by(Conversation.last_message_at.desc().nullslast(), Conversation.updated_at.desc())
    items = q.limit(100).all()
    return ConversationListOut(conversations=[_conv_out(c) for c in items], total=len(items))


@router.get("/conversations/{conversation_id}", response_model=ConversationOut)
def get_conversation(
    conversation_id: str,
    user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    conv = db.query(Conversation).filter(Conversation.id == conversation_id).first()
    if not conv:
        raise HTTPException(404, "Conversation introuvable")
    if user.id not in (conv.buyer_id, conv.seller_id):
        raise HTTPException(403, "Accès non autorisé")
    return _conv_out(conv)


@router.patch("/conversations/{conversation_id}", response_model=ConversationOut)
def update_conversation(
    conversation_id: str,
    payload: ConversationUpdate,
    user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Archive / change mode (auto ↔ human). Seul le vendeur peut changer le mode."""
    conv = db.query(Conversation).filter(Conversation.id == conversation_id).first()
    if not conv:
        raise HTTPException(404, "Conversation introuvable")
    if user.id not in (conv.buyer_id, conv.seller_id):
        raise HTTPException(403, "Accès non autorisé")

    if payload.status is not None:
        if payload.status not in ("active", "archived"):
            raise HTTPException(400, "status invalide")
        conv.status = payload.status

    if payload.mode is not None:
        if user.id != conv.seller_id:
            raise HTTPException(403, "Seul le vendeur peut changer le mode IA")
        if payload.mode not in ("auto", "human"):
            raise HTTPException(400, "mode invalide")
        conv.mode = payload.mode

    db.commit()
    db.refresh(conv)
    return _conv_out(conv)


# ---------------------------------------------------------------------------
# Messages (polling)
# ---------------------------------------------------------------------------

@router.get("/conversations/{conversation_id}/messages", response_model=List[MessageOut])
def list_messages(
    conversation_id: str,
    after: Optional[str] = Query(None, description="id du dernier message connu (pour polling)"),
    user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    conv = db.query(Conversation).filter(Conversation.id == conversation_id).first()
    if not conv:
        raise HTTPException(404, "Conversation introuvable")
    if user.id not in (conv.buyer_id, conv.seller_id):
        raise HTTPException(403, "Accès non autorisé")

    q = db.query(MessagingMessage).filter(MessagingMessage.conversation_id == conversation_id)
    if after:
        # messages plus récents que 'after'
        ref = db.query(MessagingMessage).filter(MessagingMessage.id == after).first()
        if ref:
            q = q.filter(MessagingMessage.created_at > ref.created_at)
    q = q.order_by(MessagingMessage.created_at.asc())
    msgs = q.limit(200).all()

    # Marquer comme lus
    is_buyer = user.id == conv.buyer_id
    changed = False
    for m in msgs:
        if is_buyer and not m.is_read_by_buyer:
            m.is_read_by_buyer = True
            changed = True
        if not is_buyer and not m.is_read_by_seller:
            m.is_read_by_seller = True
            changed = True
    if changed:
        if is_buyer:
            conv.unread_buyer = 0
        else:
            conv.unread_seller = 0
        db.commit()

    return [_msg_out(m) for m in msgs]


@router.post("/conversations/{conversation_id}/messages", response_model=MessageOut)
async def send_message(
    conversation_id: str,
    payload: MessageCreate,
    user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Envoie un message humain.
    Si mode=auto et config IA activée → génère aussi une réponse IA (enregistrée comme message).
    """
    conv = db.query(Conversation).filter(Conversation.id == conversation_id).first()
    if not conv:
        raise HTTPException(404, "Conversation introuvable")
    if user.id not in (conv.buyer_id, conv.seller_id):
        raise HTTPException(403, "Accès non autorisé")
    if conv.status == "archived":
        raise HTTPException(400, "Conversation archivée")

    is_buyer = user.id == conv.buyer_id
    role = "buyer" if is_buyer else "seller"

    # Contexte produit : payload ou contexte courant de la conversation
    pid = getattr(payload, "product_id", None) or conv.product_id
    pslug = getattr(payload, "product_slug", None) or conv.product_slug
    pname = getattr(payload, "product_name", None) or conv.product_name
    pprice = getattr(payload, "product_price", None)
    if pprice is None:
        pprice = conv.product_price
    pimage = getattr(payload, "product_image", None) or conv.product_image

    if getattr(payload, "product_id", None) or getattr(payload, "product_slug", None) or getattr(payload, "product_name", None):
        changed = _apply_product_to_conv(
            conv,
            product_id=getattr(payload, "product_id", None),
            product_slug=getattr(payload, "product_slug", None),
            product_name=getattr(payload, "product_name", None),
            product_price=getattr(payload, "product_price", None),
            product_image=getattr(payload, "product_image", None),
        )
        if changed:
            _system_product_message(
                db,
                conv,
                product_id=pid,
                product_slug=pslug,
                product_name=pname,
                product_price=pprice,
                product_image=pimage,
            )

    msg = MessagingMessage(
        id=new_id("msg_"),
        conversation_id=conv.id,
        sender_role=role,
        sender_id=user.id,
        content=payload.content.strip(),
        is_ai=False,
        product_id=pid,
        product_slug=pslug,
        product_name=pname,
        product_price=pprice,
        product_image=pimage,
        is_read_by_buyer=is_buyer,
        is_read_by_seller=not is_buyer,
    )
    db.add(msg)

    conv.last_message_preview = payload.content.strip()[:200]
    conv.last_message_at = datetime.now(timezone.utc)
    conv.last_message_by = role
    if is_buyer:
        conv.unread_seller = (conv.unread_seller or 0) + 1
    else:
        conv.unread_buyer = (conv.unread_buyer or 0) + 1

    db.commit()
    db.refresh(msg)

    # --- Réponse IA si mode auto et config activée ---
    if conv.mode == "auto" and is_buyer:
        config = (
            db.query(SellerChatConfig)
            .filter(SellerChatConfig.shop_id == conv.shop_id, SellerChatConfig.enabled == True)  # noqa: E712
            .first()
        )
        if config:
            try:
                history = (
                    db.query(MessagingMessage)
                    .filter(MessagingMessage.conversation_id == conv.id)
                    .order_by(MessagingMessage.created_at.desc())
                    .limit(10)
                    .all()
                )
                history = list(reversed(history))
                system = (
                    f"Tu es l'assistant de la boutique {conv.shop_name or conv.shop_slug}. "
                    "Réponds de façon utile, courte et polie en français. "
                )
                if config.custom_instructions:
                    system += config.custom_instructions + " "
                if config.context_json:
                    system += f"Contexte boutique: {config.context_json[:1500]} "
                if conv.product_name:
                    system += f"Produit concerné: {conv.product_name}. "

                hist = [
                    {
                        "role": "assistant" if m.sender_role == "ai" else "user",
                        "content": m.content,
                    }
                    for m in history
                    if m.sender_role in ("buyer", "ai")
                ]
                reply_text = await generate_reply(
                    system_prompt=system,
                    user_message=payload.content,
                    history=hist,
                )

                if reply_text:
                    ai_msg = MessagingMessage(
                        id=new_id("msg_"),
                        conversation_id=conv.id,
                        sender_role="ai",
                        sender_id=None,
                        content=reply_text,
                        is_ai=True,
                        product_id=conv.product_id,
                        product_slug=conv.product_slug,
                        product_name=conv.product_name,
                        product_price=conv.product_price,
                        product_image=conv.product_image,
                        is_read_by_buyer=False,
                        is_read_by_seller=True,
                    )
                    db.add(ai_msg)
                    conv.last_message_preview = reply_text[:200]
                    conv.last_message_at = datetime.now(timezone.utc)
                    conv.last_message_by = "ai"
                    conv.unread_buyer = (conv.unread_buyer or 0) + 1
                    db.commit()
            except Exception as e:
                print(f"[messaging] AI reply error: {e}")

    return _msg_out(msg)


# ---------------------------------------------------------------------------
# Config chatbot vendeur
# ---------------------------------------------------------------------------

@router.get("/shops/{shop_id}/chat-config", response_model=Optional[SellerChatConfigOut])
def get_seller_config(
    shop_id: str,
    user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    config = db.query(SellerChatConfig).filter(SellerChatConfig.shop_id == shop_id).first()
    if not config:
        return None
    return SellerChatConfigOut.model_validate(config)


@router.put("/shops/{shop_id}/chat-config", response_model=SellerChatConfigOut)
def upsert_seller_config(
    shop_id: str,
    payload: SellerChatConfigIn,
    user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Le vendeur configure son assistant IA (activé uniquement s'il le souhaite)."""
    config = db.query(SellerChatConfig).filter(SellerChatConfig.shop_id == shop_id).first()
    if config:
        if config.seller_id != user.id:
            raise HTTPException(403, "Seul le propriétaire de la boutique peut modifier la config")
        config.enabled = payload.enabled
        config.welcome_message = payload.welcome_message
        config.custom_instructions = payload.custom_instructions
        config.context_json = payload.context_json
    else:
        config = SellerChatConfig(
            id=new_id("cfg_"),
            shop_id=shop_id,
            seller_id=user.id,
            enabled=payload.enabled,
            welcome_message=payload.welcome_message,
            custom_instructions=payload.custom_instructions,
            context_json=payload.context_json,
        )
        db.add(config)
    db.commit()
    db.refresh(config)
    return SellerChatConfigOut.model_validate(config)
