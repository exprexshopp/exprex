"""API chat web - Exprex AI Shopping (intent LLM + catalogue déterministe)."""

from __future__ import annotations

import json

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
    sanitize_assistant_text,
    structured_focus_reply,
    structured_matches_reply,
    products_mentioned_in_text,
    list_shops,
    list_shop_cities,
    find_shops,
    format_shop_summary,
    format_shops_list,
)
from app.services.llm import classify_intent, generate_reply, explain_then_catalog
from app.services.conversation_intent import (
    resolve_intent,
    should_keep_session_focus,
    should_call_catalog,
    should_show_cards,
    apply_state_transition,
    ConversationState,
    chat_intent_for_router,
    INTENT_ABOUT_ACTIVE,
    INTENT_NEW_SEARCH,
    INTENT_TOPIC_SWITCH,
    INTENT_ORDINAL,
    INTENT_META,
    INTENT_FAQ,
    extract_product_type,
)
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

    all_products = load_catalog_products(db, shop_id=session.shop_id)
    categories = list_categories(all_products)
    shop_names = list_shops(all_products)
    cities = list_shop_cities(all_products)
    max_cards = getattr(settings, "MAX_PRODUCT_CARDS", 5)

    intent_data = await classify_intent(
        user_message=text,
        categories=categories,
        shop_names=shop_names,
        cities=cities,
    )
    intent = intent_data.get("intent") or "other"
    query = (intent_data.get("query") or text).strip()
    shop_hint = intent_data.get("shop_hint")
    city_hint = intent_data.get("city_hint")
    product_hint = intent_data.get("product_hint")

    msg_l = text.lower()
    interest_about_page = any(
        w in msg_l
        for w in (
            "intéresse", "interesse", "conseille", "que me",
            "ce produit", "cet article", "ce prix",
        )
    )

    payload_slug = getattr(payload, "product_slug", None)
    payload_name = getattr(payload, "product_name", None)
    session_slug = session.product_slug

    def _resolve_product(slug, name, price, image, desc, pid):
        found = find_product(all_products, slug=slug, name=name, price=price)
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

    # État conversationnel (meta_json) + intention unifiée
    state = ConversationState.from_json(getattr(session, "meta_json", None))
    unified = resolve_intent(
        text,
        llm_intent=intent,
        state=state,
        session_product=candidate,
    )
    intent = chat_intent_for_router(unified)

    # Focus session UNIQUEMENT si intention compatible (corrige robe collante)
    focused_product = None
    if candidate and should_keep_session_focus(
        unified, session_product=candidate, user_text=text
    ):
        focused_product = candidate
    elif interest_about_page and candidate and should_keep_session_focus(
        INTENT_ABOUT_ACTIVE, session_product=candidate, user_text=text
    ):
        focused_product = candidate

    # Libérer product_slug session si nouvelle recherche incompatible
    if unified in (INTENT_NEW_SEARCH, INTENT_TOPIC_SWITCH, INTENT_META, INTENT_FAQ):
        if candidate and not should_keep_session_focus(
            unified, session_product=candidate, user_text=text
        ):
            session.product_slug = None
            candidate = None
            focused_product = None

    search_q = product_hint or query or text
    # Ne pas appeler le catalogue pour meta/faq/greeting/etc.
    matched: list = []
    if should_call_catalog(unified) and all_products:
        # Pour new_search, ne pas polluer la query avec le nom du focus libéré
        matched = filter_products(all_products, search_q, limit=8)
    if focused_product and unified in (INTENT_ABOUT_ACTIVE, INTENT_ORDINAL, "product_focus"):
        fid = focused_product.get("id") or focused_product.get("slug")
        matched = [focused_product] + [
            p for p in matched if (p.get("id") or p.get("slug")) != fid
        ]

    reply_text = ""
    rich = None

    if intent == "greeting":
        reply_text = (
            "Bonjour ! Je suis l'assistant Exprex. "
            "Indiquez un produit, une catégorie, une boutique ou une ville."
        )

    elif intent == "identity":
        reply_text = (
            "Je suis l'assistant shopping Exprex. "
            "Je vous aide à trouver des articles, parcourir les catégories, "
            "et obtenir des infos sur les boutiques (ville, adresse, contact). "
            "Que cherchez-vous ?"
        )

    elif intent == "help":
        reply_text = (
            "Sur Exprex vous pouvez :\n"
            "• Chercher un produit ou un budget\n"
            "• Lister les catégories ou les boutiques\n"
            "• Demander les boutiques d'une ville (ex. Maroua)\n"
            "• Obtenir le résumé d'une boutique\n"
            "• Poser une question sur l'usage d'un article\n"
            "La commande se finalise ensuite avec le vendeur (WhatsApp)."
        )

    elif intent == "rejection":
        reply_text = (
            "D'accord. Précisez une catégorie, une ville, un budget "
            "ou le nom d'un article / d'une boutique."
        )

    elif intent == "list_categories":
        if categories:
            reply_text = (
                "Voici les catégories disponibles sur Exprex :\n"
                + "\n".join(f"• {c}" for c in categories)
                + "\n\nIndiquez une catégorie ou un produit pour afficher des articles."
            )
        else:
            reply_text = (
                "Les catégories se synchronisent. "
                "Réessayez dans un instant ou parcourez l'accueil Exprex."
            )

    elif intent == "list_shops":
        shops = find_shops(all_products, limit=20)
        reply_text = format_shops_list(shops)

    elif intent == "shops_by_city":
        city = city_hint or ""
        shops = find_shops(all_products, city_hint=city or None, limit=20)
        reply_text = format_shops_list(shops, city=city or city_hint or "cette ville")

    elif intent == "shop_info":
        shops = find_shops(all_products, name_hint=shop_hint or query, limit=5)
        if not shops and shop_hint:
            shops = find_shops(all_products, name_hint=shop_hint, limit=5)
        if len(shops) == 1:
            reply_text = format_shop_summary(shops[0])
            samples = []
            for p in all_products:
                if shops[0].get("shop_id") and p.get("shop_id") == shops[0].get("shop_id"):
                    samples.append(p)
                elif (p.get("shop_name") or "").lower() == (shops[0].get("shop_name") or "").lower():
                    samples.append(p)
                if len(samples) >= max_cards:
                    break
            if samples:
                rich = build_rich_payload(
                    focused=samples[0],
                    recommendations=samples[1:max_cards],
                    max_cards=max_cards,
                )
        elif shops:
            reply_text = (
                "Plusieurs boutiques correspondent. Précisez le nom :\n"
                + "\n".join(f"• {s.get('shop_name')}" for s in shops[:8])
            )
        else:
            reply_text = (
                "Je ne trouve pas cette boutique dans le catalogue synchronisé. "
                "Demandez « boutiques disponibles » pour voir la liste."
            )

    elif intent == "product_explain":
        explain_matches = matched or filter_products(all_products, search_q, limit=5)
        reply_text = await explain_then_catalog(
            user_message=text,
            matched_products=explain_matches,
        )
        reply_text = sanitize_assistant_text(reply_text or "")
        if explain_matches:
            rich = build_rich_payload(
                focused=explain_matches[0],
                recommendations=explain_matches[1:max_cards],
                max_cards=max_cards,
            )

    elif intent in ("product_search", "product_focus") or focused_product:
        if not all_products:
            reply_text = (
                "Le catalogue est momentanément indisponible. "
                "Réessayez dans un instant ou parcourez les produits sur Exprex."
            )
        elif focused_product:
            recs = [p for p in matched if (p.get("id") or p.get("slug")) != (
                focused_product.get("id") or focused_product.get("slug")
            )][:4]
            reply_text = structured_focus_reply(focused_product, alternatives=recs)
            card_products = [focused_product] + recs
            rich = build_rich_payload(
                focused=card_products[0],
                recommendations=card_products[1:max_cards],
                max_cards=max_cards,
            )
        elif matched:
            reply_text = structured_matches_reply(matched, query=search_q)
            rich = build_rich_payload(
                focused=matched[0],
                recommendations=matched[1:max_cards],
                max_cards=max_cards,
            )
        else:
            reply_text = (
                "Aucun article ne correspond précisément à cette demande. "
                "Essayez un autre mot-clé, une catégorie ou une boutique."
            )

    else:
        if not all_products:
            reply_text = (
                "Le catalogue est momentanément indisponible. "
                "Réessayez dans un instant."
            )
        else:
            system = build_system_prompt(
                products=matched if matched else all_products[: settings.CATALOG_PROMPT_LIMIT],
                shop_name=session.shop_slug,
                product_focus=None,
                focused_product=None,
                categories=categories,
            )
            shops_idx = find_shops(all_products, limit=25)
            shop_lines = []
            for s in shops_idx[:15]:
                shop_lines.append(
                    f"- {s.get('shop_name')} | ville:{s.get('shop_city') or '-'} | "
                    f"adr:{(s.get('shop_location') or '-')[:40]} | "
                    f"n={s.get('product_count') or 0}"
                )
            system += (
                "\nBoutiques (extrait public) :\n"
                + ("\n".join(shop_lines) if shop_lines else "(aucune)")
                + "\nSi on te demande une ville ou une boutique, utilise ces données uniquement.\n"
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
            cited = products_mentioned_in_text(reply_text, all_products, limit=max_cards)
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

    reply_text = sanitize_assistant_text(reply_text or "")

    # Cartes uniquement si l'intention le justifie
    if rich and not should_show_cards(unified, has_matches=True):
        if unified not in (INTENT_ABOUT_ACTIVE, "product_focus", INTENT_ORDINAL):
            rich = None
        elif unified in (INTENT_ABOUT_ACTIVE, "product_focus") and focused_product:
            # Une seule carte du produit actif max
            rich = build_rich_payload(
                focused=focused_product,
                recommendations=[],
                max_cards=1,
            )

    if not rich and all_products and reply_text and should_show_cards(
        unified, has_matches=True
    ) and intent in (
        "product_search", "product_focus", "product_explain", "other", "shop_info"
    ):
        cited = products_mentioned_in_text(reply_text, all_products, limit=max_cards)
        if cited and should_call_catalog(unified):
            rich = build_rich_payload(
                focused=cited[0],
                recommendations=cited[1:max_cards],
                max_cards=max_cards,
            )

    # Persister état conversationnel
    presented = []
    if rich:
        try:
            data = json.loads(rich) if isinstance(rich, str) else rich
            if isinstance(data, dict) and data.get("type") == "product_cards":
                presented = data.get("products") or []
        except Exception:
            presented = []
    state = apply_state_transition(
        state,
        intent=unified,
        session_product=focused_product or candidate,
        user_text=text,
        presented=presented,
    )
    try:
        session.meta_json = state.to_json()
    except Exception:
        pass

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
