"""API chat web — Exprex AI Shopping (optimisé)."""

from __future__ import annotations

from datetime import datetime, timezone, timedelta
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models.session import ChatSession
from app.models.message import ChatMessage
from app.schemas.chat import (
    SessionCreate,
    SessionOut,
    ChatSendIn,
    ChatSendOut,
    MessageOut,
)
from app.services.context import (
    build_system_prompt,
    load_catalog_products,
    filter_products,
    find_product,
    list_categories,
    build_rich_payload,
    extract_price_from_text,
    strip_markdown_links,
    sanitize_assistant_text,
    structured_focus_reply,
    structured_matches_reply,
    products_mentioned_in_text,
    is_meta_or_social,
    is_categories_intent,
    is_shops_intent,
    is_rejection_intent,
    list_shops,
)
from app.services.llm import generate_reply
from app.utils.ids import new_id

router = APIRouter(prefix="/chat", tags=["chat"])


def _session_out(s: ChatSession) -> SessionOut:
    return SessionOut.model_validate(s)


def _msg_out(m: ChatMessage) -> MessageOut:
    return MessageOut.model_validate(m)


def _find_active_session(
    db: Session, visitor_id: str, session_id: Optional[str]
) -> Optional[ChatSession]:
    if session_id:
        s = db.query(ChatSession).filter(ChatSession.id == session_id).first()
        if s and s.is_active:
            return s

    # Réutiliser la dernière session active du visiteur (évite de multiplier les sessions)
    cutoff = datetime.now(timezone.utc) - timedelta(hours=settings.SESSION_TTL_HOURS)
    q = (
        db.query(ChatSession)
        .filter(
            ChatSession.visitor_id == visitor_id,
            ChatSession.is_active == True,  # noqa: E712
        )
        .order_by(ChatSession.updated_at.desc())
    )
    s = q.first()
    if not s:
        return None
    # TTL soft : si last_message trop vieux, nouvelle session
    ref = s.last_message_at or s.created_at
    if ref and ref.replace(tzinfo=timezone.utc) < cutoff:
        return None
    return s


@router.post("/sessions", response_model=SessionOut)
def create_session(payload: SessionCreate, db: Session = Depends(get_db)):
    session = ChatSession(
        id=new_id("sess_"),
        visitor_id=payload.visitor_id,
        user_id=payload.user_id,
        shop_id=payload.shop_id,
        shop_slug=payload.shop_slug,
        product_slug=payload.product_slug,
        locale=payload.locale or "fr",
        is_active=True,
    )
    db.add(session)
    db.commit()
    db.refresh(session)
    return _session_out(session)


@router.get("/sessions/{session_id}", response_model=SessionOut)
def get_session(session_id: str, db: Session = Depends(get_db)):
    s = db.query(ChatSession).filter(ChatSession.id == session_id).first()
    if not s:
        raise HTTPException(404, "Session introuvable")
    return _session_out(s)


@router.get("/sessions/{session_id}/messages", response_model=List[MessageOut])
def list_messages(
    session_id: str,
    limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
):
    s = db.query(ChatSession).filter(ChatSession.id == session_id).first()
    if not s:
        raise HTTPException(404, "Session introuvable")
    rows = (
        db.query(ChatMessage)
        .filter(ChatMessage.session_id == session_id)
        .order_by(ChatMessage.created_at.asc())
        .limit(limit)
        .all()
    )
    return [_msg_out(m) for m in rows]


@router.post("/message", response_model=ChatSendOut)
async def send_message(payload: ChatSendIn, db: Session = Depends(get_db)):
    text = (payload.message or "").strip()
    if not text:
        raise HTTPException(400, "Message vide")
    if len(text) > 4000:
        raise HTTPException(400, "Message trop long")

    session = _find_active_session(db, payload.visitor_id, payload.session_id)

    if not session:
        session = ChatSession(
            id=new_id("sess_"),
            visitor_id=payload.visitor_id,
            user_id=payload.user_id,
            shop_id=payload.shop_id,
            shop_slug=payload.shop_slug,
            product_slug=payload.product_slug,
            is_active=True,
        )
        db.add(session)
        db.flush()
    else:
        if payload.shop_id:
            session.shop_id = payload.shop_id
        if payload.shop_slug:
            session.shop_slug = payload.shop_slug
        if payload.product_slug:
            session.product_slug = payload.product_slug
        if payload.user_id:
            session.user_id = payload.user_id

    user_msg = ChatMessage(
        id=new_id("msg_"),
        session_id=session.id,
        role="user",
        content=text,
    )
    db.add(user_msg)
    db.flush()

    # Catalogue complet
    all_products = load_catalog_products(db, shop_id=session.shop_id)

    msg_l = (text or "").lower()

    # Messages sociaux / identité : réponse courte, PAS de cartes produit
    if is_meta_or_social(text):
        if any(w in msg_l for w in ("bonjour", "salut", "hello", "bonsoir", "hey")):
            reply_text = (
                "Bonjour ! Je suis l'assistant Exprex. "
                "Indiquez un produit, une catégorie ou un budget."
            )
        elif any(w in msg_l for w in ("qui es", "qui etes", "c'est quoi", "aide")):
            reply_text = (
                "Je suis l'assistant shopping Exprex. "
                "Je vous aide à trouver des articles sur le catalogue "
                "(prix, boutiques, catégories). Que cherchez-vous ?"
            )
        elif any(w in msg_l for w in ("merci", "thanks")):
            reply_text = "Avec plaisir. Dites-moi si vous cherchez un autre article."
        elif any(w in msg_l for w in ("comment vas", "ca va", "ça va", "comment allez")):
            reply_text = "Très bien, merci. Comment puis-je vous aider sur Exprex ?"
        else:
            reply_text = (
                "Je suis là pour vous aider à trouver des produits sur Exprex. "
                "Indiquez un nom d'article, une catégorie ou un budget."
            )
        reply_text = sanitize_assistant_text(reply_text)
        bot_msg = ChatMessage(
            id=new_id("msg_"),
            session_id=session.id,
            role="assistant",
            content=reply_text,
            rich_json=None,
        )
        db.add(bot_msg)
        session.last_message_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(user_msg)
        db.refresh(bot_msg)
        return ChatSendOut(
            session_id=session.id,
            user_message=_msg_out(user_msg),
            assistant_message=_msg_out(bot_msg),
        )

    interest_about_page = any(
        w in msg_l
        for w in (
            "intéresse", "interesse", "conseille", "que me",
            "ce produit", "cet article", "ce prix",
        )
    )

    # Produit envoyé par le front (fiche ouverte) — ne s'applique QUE si le message
    # parle encore de ce produit. Sinon "pc" / "yes" garderaient la Robe de la session.
    payload_slug = getattr(payload, "product_slug", None)
    payload_name = getattr(payload, "product_name", None)
    session_slug = session.product_slug

    def _resolve_product(slug, name, price, image, desc, pid):
        found = find_product(
            all_products, slug=slug, name=name, price=price
        )
        if found:
            return found
        if slug or name:
            return {
                "id": pid or slug,
                "slug": slug,
                "name": name or slug,
                "price": price or 0,
                "description": desc or "",
                "image": image,
                "in_stock": True,
                "shop_name": getattr(payload, "shop_slug", None) or session.shop_slug,
                "shop_id": session.shop_id,
                "category": None,
            }
        return None

    candidate = None
    if payload_slug or payload_name:
        candidate = _resolve_product(
            payload_slug,
            payload_name,
            getattr(payload, "product_price", None),
            getattr(payload, "product_image", None),
            getattr(payload, "product_description", None),
            getattr(payload, "product_id", None),
        )
    elif session_slug:
        candidate = find_product(all_products, slug=session_slug)

    focused_product = None
    if candidate:
        cname = (candidate.get("name") or "").lower()
        cslug = (candidate.get("slug") or "").lower()
        relates = False
        if cname and cname in msg_l:
            relates = True
        if cslug and cslug.replace("-", " ") in msg_l:
            relates = True
        if interest_about_page and (payload_slug or payload_name):
            # Message type "Je m'intéresse à …" depuis la fiche ouverte
            relates = True
        if relates:
            focused_product = candidate

    # Recherche : uniquement le texte utilisateur (pas le nom du produit de session)
    matched = filter_products(all_products, text, limit=8)
    if focused_product:
        fid = focused_product.get("id") or focused_product.get("slug")
        matched = [focused_product] + [
            p for p in matched if (p.get("id") or p.get("slug")) != fid
        ]

    recs = []
    if focused_product:
        fname = (focused_product.get("name") or "").lower()
        fcat = (focused_product.get("category") or "").lower()
        fid = focused_product.get("id") or focused_product.get("slug")
        for p in matched + all_products:
            key = p.get("id") or p.get("slug")
            if key == fid:
                continue
            pn = (p.get("name") or "").lower()
            pc = (p.get("category") or "").lower()
            if fname and (fname in pn or pn in fname):
                recs.append(p)
            elif fcat and pc == fcat and len(recs) < 2:
                recs.append(p)
            if len(recs) >= 4:
                break
    else:
        recs = list(matched[:4])

    # Intentions conversationnelles (prioritaires sur la recherche produit)
    categories_q = is_categories_intent(text)
    shops_q = is_shops_intent(text)
    rejection_q = is_rejection_intent(text)

    product_intent = any(
        w in msg_l
        for w in (
            "intéresse", "interesse", "conseille", "recommande",
            "cherche", "montre", "prix",
            "robe", "talon", "pc", "ordinateur", "chaussure", "parfum", "ensemble",
            "gaming", "électronique", "electronique", "ssd", "budget",
            "projecteur", "moniteur", "laptop", "telephone", "smartphone",
        )
    )
    # "propose" seul ne force pas le mode produit si on demande des catégories
    if "propose" in msg_l and not categories_q and not shops_q:
        product_intent = True
    if any(w in msg_l for w in ("produit", "article")) and not categories_q and not shops_q:
        # "pas de produits" = rejection, pas intent produit
        if not rejection_q:
            product_intent = True

    greeting = any(
        msg_l.strip() == w or msg_l.strip().startswith(w + " ")
        for w in ("bonjour", "salut", "hello", "bonsoir", "hey")
    )

    reply_text = ""
    rich = None

    # 1) Catégories (même si "disponible" / "propose" dans la phrase)
    if categories_q:
        cats = list_categories(all_products)
        if cats:
            reply_text = (
                "Voici les catégories disponibles sur Exprex :\n"
                + "\n".join(f"• {c}" for c in cats)
                + "\n\nIndiquez une catégorie ou un nom de produit pour afficher des articles."
            )
        else:
            reply_text = (
                "Les catégories se synchronisent. "
                "Réessayez dans un instant ou parcourez l'accueil Exprex."
            )
        # Jamais de cartes produit pour une question catégories
        matched = []
        focused_product = None
    # 2) Boutiques / vendeurs
    elif shops_q:
        shops = list_shops(all_products)
        if shops:
            reply_text = (
                "Boutiques présentes sur le catalogue :\n"
                + "\n".join(f"• {s}" for s in shops)
                + "\n\nDonnez le nom d'une boutique ou d'un produit pour affiner."
            )
        else:
            reply_text = "Aucune boutique n'est encore listée dans le catalogue synchronisé."
        matched = []
        focused_product = None
    # 3) Refus ("j'en veux pas", "pas de produits")
    elif rejection_q and not product_intent:
        reply_text = (
            "D'accord. Dites-moi plutôt une catégorie, un budget "
            "ou le nom d'un article que vous recherchez."
        )
        matched = []
        focused_product = None
    elif greeting and len(msg_l) < 40 and not product_intent:
        reply_text = (
            "Bonjour ! Je suis l'assistant Exprex. "
            "Indiquez un produit, une catégorie ou un budget."
        )
    elif not all_products:
        reply_text = (
            "Le catalogue est momentanément indisponible. "
            "Réessayez dans un instant ou parcourez les produits sur Exprex."
        )
    elif product_intent or focused_product or matched:
        # Toujours attacher des cartes si on a un focus ou des matches catalogue
        max_cards = getattr(settings, "MAX_PRODUCT_CARDS", 5)
        card_products = []
        if focused_product:
            reply_text = structured_focus_reply(focused_product, alternatives=recs)
            card_products = [focused_product] + list(recs or [])
        elif matched:
            reply_text = structured_matches_reply(matched, query=text)
            card_products = list(matched)
        else:
            reply_text = (
                "Aucun article ne correspond précisément à cette demande dans le catalogue. "
                "Essayez un autre mot-clé ou une catégorie (Mode, Électronique…)."
            )
        reply_text = sanitize_assistant_text(reply_text or "")
        if card_products:
            rich = build_rich_payload(
                focused=card_products[0],
                recommendations=card_products[1:max_cards],
                max_cards=max_cards,
            )
        elif matched:
            rich = build_rich_payload(
                focused=matched[0],
                recommendations=matched[1:max_cards],
                max_cards=max_cards,
            )
    else:
        system = build_system_prompt(
            products=matched if matched else all_products[: settings.CATALOG_PROMPT_LIMIT],
            shop_name=session.shop_slug,
            product_focus=None,
            focused_product=None,
            categories=list_categories(all_products),
        )
        history_rows = (
            db.query(ChatMessage)
            .filter(ChatMessage.session_id == session.id)
            .order_by(ChatMessage.created_at.desc())
            .limit(settings.MAX_HISTORY_MESSAGES)
            .all()
        )
        history = [
            {
                "role": m.role if m.role in ("user", "assistant") else "user",
                "content": m.content,
            }
            for m in reversed(history_rows)
            if m.id != user_msg.id
        ]
        reply_text = await generate_reply(
            system_prompt=system,
            history=history,
            user_message=text,
            products_for_mock=all_products,
            focused_product=None,
        )
        reply_text = sanitize_assistant_text(reply_text or "")
        max_cards = getattr(settings, "MAX_PRODUCT_CARDS", 5)
        cited = products_mentioned_in_text(reply_text, all_products, limit=max_cards)
        # Préférer les matches de la requête, puis les produits cités dans le texte
        pool = []
        seen = set()
        for p in list(matched or []) + list(cited or []):
            key = p.get("id") or p.get("slug")
            if not key or key in seen:
                continue
            seen.add(key)
            pool.append(p)
            if len(pool) >= max_cards:
                break
        if pool:
            rich = build_rich_payload(
                focused=pool[0],
                recommendations=pool[1:max_cards],
                max_cards=max_cards,
            )

    # Filet de sécurité final (anti "—", anti stock, anti liens)
    reply_text = sanitize_assistant_text(reply_text or "")
    max_cards = getattr(settings, "MAX_PRODUCT_CARDS", 5)
    # Si des produits sont listés dans le texte ou matchés mais rich vide, re-détecter
    if not rich and all_products:
        cited = products_mentioned_in_text(reply_text or "", all_products, limit=max_cards)
        pool = []
        seen = set()
        for p in list(matched or []) + list(cited or []):
            key = p.get("id") or p.get("slug")
            if not key or key in seen:
                continue
            seen.add(key)
            pool.append(p)
            if len(pool) >= max_cards:
                break
        if pool:
            rich = build_rich_payload(
                focused=pool[0],
                recommendations=pool[1:max_cards],
                max_cards=max_cards,
            )

    bot_msg = ChatMessage(
        id=new_id("msg_"),
        session_id=session.id,
        role="assistant",
        content=reply_text,
        rich_json=rich,
    )
    db.add(bot_msg)
    session.last_message_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(user_msg)
    db.refresh(bot_msg)

    return ChatSendOut(
        session_id=session.id,
        user_message=_msg_out(user_msg),
        assistant_message=_msg_out(bot_msg),
    )
