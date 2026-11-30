"""
Pont Exprex backend ↔ service chatbot (AI Shopping + messagerie native).
Endpoints sous /api/chatbot/* — y compris /api/chatbot/messaging/*
Le JWT Authorization est transmis au service chatbot pour la messagerie.
"""

from __future__ import annotations

import os
from typing import Any, Optional

import httpx
from fastapi import APIRouter, Depends, Header, HTTPException, Request
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.product import Product

router = APIRouter(prefix="/api/chatbot", tags=["chatbot"])

CHATBOT_URL = os.getenv("CHATBOT_URL", "http://127.0.0.1:8001").rstrip("/")
CHATBOT_TIMEOUT = float(os.getenv("CHATBOT_TIMEOUT", "30"))


async def _chatbot_request(
    method: str,
    path: str,
    *,
    json: Optional[dict] = None,
    params: Optional[dict] = None,
    authorization: Optional[str] = None,
) -> Any:
    url = f"{CHATBOT_URL}{path}"
    headers: dict[str, str] = {}
    if authorization:
        headers["Authorization"] = authorization
    try:
        async with httpx.AsyncClient(timeout=CHATBOT_TIMEOUT) as client:
            r = await client.request(
                method, url, json=json, params=params, headers=headers or None
            )
    except httpx.RequestError as e:
        raise HTTPException(
            status_code=503,
            detail=f"Service chatbot indisponible ({CHATBOT_URL}): {e}",
        ) from e
    if r.status_code >= 400:
        try:
            detail = r.json()
        except Exception:
            detail = r.text
        raise HTTPException(status_code=r.status_code, detail=detail)
    if r.status_code == 204 or not r.content:
        return None
    return r.json()


def _products_payload(db: Session, shop_id: Optional[str] = None) -> list[dict]:
    """Produits + infos boutique visibles client (ville, adresse, contact)."""
    from app.models.shop import Shop

    q = db.query(Product)
    if shop_id:
        q = q.filter(Product.shop_id == shop_id)
    rows = q.limit(500).all()

    shop_ids = {p.shop_id for p in rows if p.shop_id}
    shops = {}
    if shop_ids:
        for s in db.query(Shop).filter(Shop.id.in_(list(shop_ids))).all():
            shops[s.id] = s

    out = []
    for p in rows:
        shop = shops.get(p.shop_id)
        out.append(
            {
                "id": p.id,
                "name": p.name,
                "description": getattr(p, "description", None) or "",
                "price": float(p.price or 0),
                "slug": p.slug,
                "in_stock": bool(p.in_stock),
                "image": p.image,
                "category": p.category,
                "shop_id": p.shop_id,
                "shop_name": getattr(p, "shop_name", None) or (shop.name if shop else None),
                "shop_slug": getattr(p, "shop_slug", None) or (shop.slug if shop else None),
                "shop_whatsapp": getattr(p, "shop_whatsapp", None)
                or (getattr(shop, "whatsapp_number", None) if shop else None),
                "shop_city": shop.city if shop else None,
                "shop_location": shop.location if shop else None,
                "shop_phone": shop.phone if shop else None,
                "shop_description": (shop.description if shop else None) or "",
                "shop_hours": getattr(shop, "hours", None) if shop else None,
                "shop_facebook": getattr(shop, "facebook", None) if shop else None,
                "shop_instagram": getattr(shop, "instagram", None) if shop else None,
            }
        )
    return out


# ---------------------------------------------------------------------------
# Assistant IA (inchangé)
# ---------------------------------------------------------------------------


@router.get("/health")
async def chatbot_health():
    try:
        data = await _chatbot_request("GET", "/api/health")
        return {"bridge": "ok", "chatbot": data}
    except HTTPException as e:
        return {"bridge": "ok", "chatbot": {"status": "down", "detail": e.detail}}


@router.post("/message")
async def proxy_message(data: dict):
    return await _chatbot_request("POST", "/api/chat/message", json=data)


@router.get("/sessions/{session_id}/messages")
async def proxy_messages(session_id: str):
    return await _chatbot_request("GET", f"/api/chat/sessions/{session_id}/messages")


@router.post("/catalog/sync-marketplace")
async def sync_marketplace(db: Session = Depends(get_db)):
    products = _products_payload(db)
    return await _chatbot_request(
        "POST",
        "/api/catalog/sync",
        json={"scope": "marketplace", "products": products},
    )


@router.post("/catalog/sync-shop/{shop_id}")
async def sync_shop(shop_id: str, db: Session = Depends(get_db)):
    products = _products_payload(db, shop_id=shop_id)
    return await _chatbot_request(
        "POST",
        "/api/catalog/sync",
        json={"scope": f"shop:{shop_id}", "products": products},
    )


# ---------------------------------------------------------------------------
# Messagerie native (proxy → chatbot /api/messaging/*)
# Front appelle: /api/chatbot/messaging/...
# ---------------------------------------------------------------------------


@router.post("/messaging/conversations")
async def proxy_create_conversation(
    data: dict,
    authorization: Optional[str] = Header(None),
):
    return await _chatbot_request(
        "POST",
        "/api/messaging/conversations",
        json=data,
        authorization=authorization,
    )


@router.get("/messaging/conversations")
async def proxy_list_conversations(
    request: Request,
    authorization: Optional[str] = Header(None),
):
    params = dict(request.query_params)
    return await _chatbot_request(
        "GET",
        "/api/messaging/conversations",
        params=params,
        authorization=authorization,
    )


@router.get("/messaging/conversations/{conversation_id}")
async def proxy_get_conversation(
    conversation_id: str,
    authorization: Optional[str] = Header(None),
):
    return await _chatbot_request(
        "GET",
        f"/api/messaging/conversations/{conversation_id}",
        authorization=authorization,
    )


@router.patch("/messaging/conversations/{conversation_id}")
async def proxy_update_conversation(
    conversation_id: str,
    data: dict,
    authorization: Optional[str] = Header(None),
):
    return await _chatbot_request(
        "PATCH",
        f"/api/messaging/conversations/{conversation_id}",
        json=data,
        authorization=authorization,
    )


@router.get("/messaging/conversations/{conversation_id}/messages")
async def proxy_list_messages(
    conversation_id: str,
    request: Request,
    authorization: Optional[str] = Header(None),
):
    params = dict(request.query_params)
    return await _chatbot_request(
        "GET",
        f"/api/messaging/conversations/{conversation_id}/messages",
        params=params,
        authorization=authorization,
    )


@router.post("/messaging/conversations/{conversation_id}/messages")
async def proxy_send_message(
    conversation_id: str,
    data: dict,
    authorization: Optional[str] = Header(None),
):
    return await _chatbot_request(
        "POST",
        f"/api/messaging/conversations/{conversation_id}/messages",
        json=data,
        authorization=authorization,
    )


@router.get("/messaging/shops/{shop_id}/chat-config")
async def proxy_get_config(
    shop_id: str,
    authorization: Optional[str] = Header(None),
):
    return await _chatbot_request(
        "GET",
        f"/api/messaging/shops/{shop_id}/chat-config",
        authorization=authorization,
    )


@router.put("/messaging/shops/{shop_id}/chat-config")
async def proxy_put_config(
    shop_id: str,
    data: dict,
    authorization: Optional[str] = Header(None),
):
    return await _chatbot_request(
        "PUT",
        f"/api/messaging/shops/{shop_id}/chat-config",
        json=data,
        authorization=authorization,
    )
