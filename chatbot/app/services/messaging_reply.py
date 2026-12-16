"""Branchement IA messagerie — même moteur d'intention que le chat web."""
from __future__ import annotations

import json
from typing import Any, Dict, List, Optional, Tuple

from app.services.conversation_context import (
    build_llm_history,
    build_system_prompt,
    derive_criteria,
    filter_catalog,
    ordinal_index,
    product_card_payload,
    resolve_ordinal,
)
from app.services.conversation_intent import (
    INTENT_ABOUT_ACTIVE,
    INTENT_FAQ,
    INTENT_META,
    INTENT_NEW_SEARCH,
    INTENT_ORDINAL,
    INTENT_TOPIC_SWITCH,
    ConversationState,
    resolve_intent,
    should_call_catalog,
    should_show_cards,
    apply_state_transition,
)


def prepare_ai_turn(
    *,
    shop_name: Optional[str],
    custom_instructions: Optional[str],
    context_json: Optional[str],
    history_messages: List[Dict[str, Any]],
    user_text: str,
    catalog: List[Dict[str, Any]],
    active_product: Optional[Dict[str, Any]] = None,
    state: Optional[ConversationState] = None,
) -> Tuple[str, List[Dict[str, str]], Optional[str], Optional[Dict[str, Any]], ConversationState]:
    state = state or ConversationState()
    unified = resolve_intent(
        user_text,
        llm_intent=None,
        state=state,
        session_product=active_product,
    )

    focused = None
    if unified == INTENT_ORDINAL:
        focused = resolve_ordinal(user_text, history_messages)
        if focused is None and ordinal_index(user_text):
            focused = {"name": None, "unresolved": True}
    elif unified == INTENT_ABOUT_ACTIVE and active_product:
        focused = active_product
    elif unified in (INTENT_NEW_SEARCH, INTENT_TOPIC_SWITCH):
        focused = None
        active_product = None

    criteria = derive_criteria(history_messages)
    matched: List[Dict[str, Any]] = []
    if should_call_catalog(unified) and not (focused and focused.get("unresolved")):
        matched = filter_catalog(catalog, criteria)

    if focused and focused.get("unresolved"):
        system = (
            f"Tu es l'assistant de la boutique {shop_name or 'Exprex'}. "
            "Le client fait référence à un produit par son rang, mais aucun produit n'a été présenté "
            "à cette position. Dis-le clairement. N'invente pas de produit."
        )
        cards = None
    elif unified in (INTENT_META, INTENT_FAQ):
        system = (
            f"Tu es l'assistant de la boutique {shop_name or 'Exprex'}. "
            "Réponds brièvement sans catalogue. Pour la livraison, renvoyer vers le vendeur. "
            "Ne révèle pas de détails techniques internes (LLM, code)."
        )
        if custom_instructions:
            system += " " + custom_instructions[:800]
        cards = None
        matched = []
    elif focused and not focused.get("unresolved"):
        lines = [
            f"- {focused.get('name')} | {focused.get('price')} FCFA | stock={focused.get('in_stock', True)}"
        ]
        system = build_system_prompt(
            shop_name=shop_name,
            custom_instructions=custom_instructions,
            context_json=context_json,
            criteria=criteria,
            focused_product=focused,
            catalog_lines=lines,
        )
        cards = None
    else:
        lines = [
            f"- {p.get('name')} | {p.get('price')} FCFA | {p.get('brand') or ''} | stock={p.get('in_stock', True)}"
            for p in matched
        ]
        system = build_system_prompt(
            shop_name=shop_name,
            custom_instructions=custom_instructions,
            context_json=context_json,
            criteria=criteria,
            focused_product=None,
            catalog_lines=lines,
        )
        cards = (
            product_card_payload(matched)
            if should_show_cards(unified, has_matches=bool(matched))
            else None
        )

    hist = build_llm_history(history_messages, user_text)
    presented = []
    if cards:
        try:
            presented = json.loads(cards).get("products") or []
        except Exception:
            presented = []
    state = apply_state_transition(
        state,
        intent=unified,
        session_product=focused if focused and not focused.get("unresolved") else active_product,
        user_text=user_text,
        presented=presented,
    )
    return system, hist, cards, focused, state
