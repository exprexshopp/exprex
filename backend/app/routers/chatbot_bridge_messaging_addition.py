# === À AJOUTER dans backend/app/routers/chatbot_bridge.py ===
# Proxy transparent pour la messagerie native (JWT transmis automatiquement via headers)

from fastapi import Request, Header
from typing import Optional as Opt

# Remplacer ou étendre _chatbot_request pour accepter headers Authorization


async def _chatbot_request_auth(
    method: str,
    path: str,
    *,
    json: Opt[dict] = None,
    params: Opt[dict] = None,
    authorization: Opt[str] = None,
) -> Any:
    url = f"{CHATBOT_URL}{path}"
    headers = {}
    if authorization:
        headers["Authorization"] = authorization
    try:
        async with httpx.AsyncClient(timeout=CHATBOT_TIMEOUT) as client:
            r = await client.request(method, url, json=json, params=params, headers=headers)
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


# --- Routes messagerie (proxy) ---

@router.post("/messaging/conversations")
async def proxy_create_conversation(
    data: dict,
    authorization: Opt[str] = Header(None),
):
    return await _chatbot_request_auth(
        "POST", "/api/messaging/conversations", json=data, authorization=authorization
    )


@router.get("/messaging/conversations")
async def proxy_list_conversations(
    request: Request,
    authorization: Opt[str] = Header(None),
):
    params = dict(request.query_params)
    return await _chatbot_request_auth(
        "GET", "/api/messaging/conversations", params=params, authorization=authorization
    )


@router.get("/messaging/conversations/{conversation_id}")
async def proxy_get_conversation(
    conversation_id: str,
    authorization: Opt[str] = Header(None),
):
    return await _chatbot_request_auth(
        "GET", f"/api/messaging/conversations/{conversation_id}", authorization=authorization
    )


@router.patch("/messaging/conversations/{conversation_id}")
async def proxy_update_conversation(
    conversation_id: str,
    data: dict,
    authorization: Opt[str] = Header(None),
):
    return await _chatbot_request_auth(
        "PATCH",
        f"/api/messaging/conversations/{conversation_id}",
        json=data,
        authorization=authorization,
    )


@router.get("/messaging/conversations/{conversation_id}/messages")
async def proxy_list_messages(
    conversation_id: str,
    request: Request,
    authorization: Opt[str] = Header(None),
):
    params = dict(request.query_params)
    return await _chatbot_request_auth(
        "GET",
        f"/api/messaging/conversations/{conversation_id}/messages",
        params=params,
        authorization=authorization,
    )


@router.post("/messaging/conversations/{conversation_id}/messages")
async def proxy_send_message(
    conversation_id: str,
    data: dict,
    authorization: Opt[str] = Header(None),
):
    return await _chatbot_request_auth(
        "POST",
        f"/api/messaging/conversations/{conversation_id}/messages",
        json=data,
        authorization=authorization,
    )


@router.get("/messaging/shops/{shop_id}/chat-config")
async def proxy_get_config(
    shop_id: str,
    authorization: Opt[str] = Header(None),
):
    return await _chatbot_request_auth(
        "GET", f"/api/messaging/shops/{shop_id}/chat-config", authorization=authorization
    )


@router.put("/messaging/shops/{shop_id}/chat-config")
async def proxy_put_config(
    shop_id: str,
    data: dict,
    authorization: Opt[str] = Header(None),
):
    return await _chatbot_request_auth(
        "PUT",
        f"/api/messaging/shops/{shop_id}/chat-config",
        json=data,
        authorization=authorization,
    )
