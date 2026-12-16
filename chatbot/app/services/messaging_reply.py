"""Branchement IA messagerie : à appeler depuis send_message à la place du prompt minimal."""
from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

from app.services.conversation_context import (
    build_llm_history,
    build_system_prompt,
    derive_criteria,
    filter_catalog,
    ordinal_index,
    product_card_payload,
    resolve_ordinal,
    should_show_cards,
)


def prepare_ai_turn(
    *,
    shop_name: Optional[str],
    custom_instructions: Optional[str],
    context_json: Optional[str],
    history_messages: List[Dict[str, Any]],
    user_text: str,
    catalog: List[Dict[str, Any]],
) -> Tuple[str, List[Dict[str, str]], Optional[str], Optional[Dict[str, Any]]]:
    """Retourne system_prompt, history LLM, rich_json cartes ou None, produit focus."""
    criteria = derive_criteria(history_messages)
    focused = resolve_ordinal(user_text, history_messages)
    if focused is None and ordinal_index(user_text):
        focused = {"name": None, "unresolved": True}

    matched = (
        filter_catalog(catalog, criteria)
        if not (focused and focused.get("unresolved"))
        else []
    )

    if focused and not focused.get("unresolved"):
        lines = [
            f"- {focused.get('name')} | {focused.get('price')} FCFA | stock={focused.get('in_stock', True)}"
        ]
    else:
        lines = [
            f"- {p.get('name')} | {p.get('price')} FCFA | {p.get('brand') or ''} | stock={p.get('in_stock', True)}"
            for p in matched
        ]

    if focused and focused.get("unresolved"):
        system = (
            f"Tu es l'assistant de la boutique {shop_name or 'Exprex'}. "
            "Le client fait référence à un produit par son rang, mais aucun produit n'a été présenté "
            "auparavant à cette position. Dis-le clairement. N'invente pas de produit."
        )
        cards = None
    else:
        system = build_system_prompt(
            shop_name=shop_name,
            custom_instructions=custom_instructions,
            context_json=context_json,
            criteria=criteria,
            focused_product=None if not focused or focused.get("unresolved") else focused,
            catalog_lines=lines,
        )
        show = should_show_cards(
            user_text, has_ordinal=ordinal_index(user_text) is not None
        )
        cards = product_card_payload(matched) if show else None

    hist = build_llm_history(history_messages, user_text)
    return system, hist, cards, focused
