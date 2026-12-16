"""Moteur d'intention et d'état conversationnel partagé (chat web + messagerie).

Ne remplace pas classify_intent LLM : affine / corrige le résultat et gère
active_product, critères et transitions avant tout appel catalogue.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field, asdict
from typing import Any, Dict, List, Optional

# --- Intent unifié (plan) + mapping vers intents chat existants ---

INTENT_NEW_SEARCH = "new_search"
INTENT_REFINE = "refine_criteria"
INTENT_ABOUT_ACTIVE = "about_active_product"
INTENT_ORDINAL = "ordinal"
INTENT_FAQ = "faq"
INTENT_META = "meta"
INTENT_TOPIC_SWITCH = "topic_switch"
INTENT_HUMAN = "human_handoff"
INTENT_GREETING = "greeting"
INTENT_LIST_CATEGORIES = "list_categories"
INTENT_LIST_SHOPS = "list_shops"
INTENT_SHOP_INFO = "shop_info"
INTENT_SHOPS_BY_CITY = "shops_by_city"
INTENT_EXPLAIN = "product_explain"
INTENT_REJECTION = "rejection"
INTENT_OTHER = "other"

# Intents qui autorisent le catalogue / les cartes
CATALOG_INTENTS = {
    INTENT_NEW_SEARCH,
    INTENT_REFINE,
    INTENT_TOPIC_SWITCH,
    "product_search",
    "product_focus",
    INTENT_ABOUT_ACTIVE,
    INTENT_ORDINAL,
    INTENT_EXPLAIN,
}

NO_CATALOG_INTENTS = {
    INTENT_FAQ,
    INTENT_META,
    INTENT_GREETING,
    INTENT_REJECTION,
    INTENT_HUMAN,
    "identity",
    "help",
    INTENT_LIST_CATEGORIES,
    INTENT_LIST_SHOPS,
    INTENT_SHOPS_BY_CITY,
}

PRODUCT_TYPES = [
    "ordinateur portable", "ordinateur", "laptop", "computer", "pc",
    "telephone", "téléphone", "smartphone", "phone",
    "onduleur", "ssd", "hdd", "tablette", "imprimante", "écran", "ecran",
    "robe", "talon", "parfum", "chaussure", "ensemble", "jupe", "haut",
]

TOPIC_SWITCH_RE = re.compile(
    r"\b(finalement|plut[oô]t|en fait|change(?:r)?|autre chose|"
    r"je (?:veux|voudrais|pr[eé]f[eè]re)|plutot)\b",
    re.I,
)

META_RE = re.compile(
    r"\b(mod[eè]le\s+llm|language de programmation|langage de programmation|"
    r"es[- ]?tu s[eé]curis|informations? de conception|comment (?:pense|peux).{0,20}am[eé]lior|"
    r"quel (?:mod[eè]le|ia|llm)|openai|gpt)\b",
    re.I,
)

FAQ_RE = re.compile(
    r"\b(livraison|comment fonctionne exprex|[aà] quoi sert exprex|"
    r"disponible dans combien de ville|combien de boutique|"
    r"horaires?|whatsapp|commande)\b",
    re.I,
)

ABOUT_ACTIVE_RE = re.compile(
    r"\b(sa ram|son processeur|son autonomie|son prix|la ram|le prix|"
    r"est[- ]il disponible|disponible\?|r[eé]tro[eé]clair|"
    r"ce produit|cet article|cette robe|ce pc|ce laptop|"
    r"int[eé]resse|conseille|que me)\b",
    re.I,
)

ORDINAL_RE = re.compile(
    r"\b(premier|1er|deuxi[eè]me|2e|troisi[eè]me|3e|quatri[eè]me|4e|"
    r"cinqui[eè]me|5e|num[eé]ro\s*[1-5]|le\s+[1-5][eè]?)\b",
    re.I,
)

SEARCH_RE = re.compile(
    r"\b(je cherche|cherche|propose(?:-moi| moi)?|montre(?:-moi| moi)?|"
    r"recommande|gaming|gta|software|ing[eé]nierie|computer|ordinateur|"
    r"laptop|pc\b|t[eé]l[eé]phone|smartphone)\b",
    re.I,
)


@dataclass
class ConversationState:
    intent: str = INTENT_OTHER
    active_product: Optional[Dict[str, Any]] = None
    last_presented_products: List[Dict[str, Any]] = field(default_factory=list)
    search_criteria: Dict[str, Any] = field(
        default_factory=lambda: {
            "type": None,
            "brand": None,
            "budget": None,
            "city": None,
            "rejected": [],
        }
    )
    topic: Optional[str] = None
    mode: str = "auto"
    focus_cleared: bool = False

    def to_json(self) -> str:
        return json.dumps(asdict(self), ensure_ascii=False)

    @classmethod
    def from_json(cls, raw: Optional[str]) -> "ConversationState":
        if not raw:
            return cls()
        try:
            data = json.loads(raw)
            return cls(
                intent=data.get("intent") or INTENT_OTHER,
                active_product=data.get("active_product"),
                last_presented_products=data.get("last_presented_products") or [],
                search_criteria=data.get("search_criteria")
                or {"type": None, "brand": None, "budget": None, "city": None, "rejected": []},
                topic=data.get("topic"),
                mode=data.get("mode") or "auto",
                focus_cleared=bool(data.get("focus_cleared")),
            )
        except Exception:
            return cls()


def _norm(s: str) -> str:
    return (s or "").strip().lower()


def extract_product_type(text: str) -> Optional[str]:
    t = _norm(text)
    for name in sorted(PRODUCT_TYPES, key=len, reverse=True):
        if name in t or re.search(rf"\b{re.escape(name)}\b", t):
            if name in ("laptop", "computer", "pc", "ordinateur portable"):
                return "ordinateur"
            if name in ("telephone", "téléphone", "smartphone", "phone"):
                return "téléphone"
            return name
    return None


def types_compatible(a: Optional[str], b: Optional[str]) -> bool:
    if not a or not b:
        return True
    a, b = _norm(a), _norm(b)
    if a == b:
        return True
    family = {
        "ordinateur": {"ordinateur", "ordinateur portable", "laptop", "pc", "computer"},
        "téléphone": {"téléphone", "telephone", "smartphone", "phone"},
        "robe": {"robe"},
    }
    for group in family.values():
        if a in group and b in group:
            return True
    return False


def map_llm_intent(llm_intent: str) -> str:
    m = {
        "greeting": INTENT_GREETING,
        "identity": INTENT_META,
        "rejection": INTENT_REJECTION,
        "help": INTENT_FAQ,
        "list_categories": INTENT_LIST_CATEGORIES,
        "list_shops": INTENT_LIST_SHOPS,
        "shops_by_city": INTENT_SHOPS_BY_CITY,
        "shop_info": INTENT_SHOP_INFO,
        "product_search": INTENT_NEW_SEARCH,
        "product_focus": INTENT_ABOUT_ACTIVE,
        "product_explain": INTENT_EXPLAIN,
        "other": INTENT_OTHER,
    }
    return m.get((llm_intent or "").strip().lower(), INTENT_OTHER)


def classify_local(
    text: str,
    *,
    state: Optional[ConversationState] = None,
    session_product: Optional[Dict[str, Any]] = None,
) -> str:
    """Classification locale prioritaire (ne dépend pas du LLM)."""
    t = (text or "").strip()
    if not t:
        return INTENT_OTHER
    if META_RE.search(t):
        return INTENT_META
    if re.match(r"^(bonjour|salut|hello|hey|bonsoir)\b", t, re.I) and len(t) < 40:
        return INTENT_GREETING
    if FAQ_RE.search(t):
        return INTENT_FAQ
    if ORDINAL_RE.search(t):
        return INTENT_ORDINAL
    if ABOUT_ACTIVE_RE.search(t) and (session_product or (state and state.active_product)):
        # pas une nouvelle catégorie de produit dans le message
        new_type = extract_product_type(t)
        active = session_product or (state.active_product if state else None)
        active_name = _norm((active or {}).get("name") or "")
        if new_type and active_name and not types_compatible(new_type, extract_product_type(active_name) or active_name):
            return INTENT_TOPIC_SWITCH
        if new_type and active and not types_compatible(new_type, extract_product_type(active_name)):
            # "je veux un ordinateur" while on robe
            if SEARCH_RE.search(t):
                return INTENT_NEW_SEARCH
        return INTENT_ABOUT_ACTIVE
    if TOPIC_SWITCH_RE.search(t) and extract_product_type(t):
        return INTENT_TOPIC_SWITCH
    new_type = extract_product_type(t)
    if new_type and session_product:
        prev = extract_product_type(session_product.get("name") or "") or _norm(
            session_product.get("name") or ""
        )
        if prev and not types_compatible(new_type, prev) and (
            SEARCH_RE.search(t) or len(t) < 80
        ):
            return INTENT_TOPIC_SWITCH if TOPIC_SWITCH_RE.search(t) else INTENT_NEW_SEARCH
    if SEARCH_RE.search(t) or new_type:
        return INTENT_NEW_SEARCH
    return INTENT_OTHER


def resolve_intent(
    text: str,
    *,
    llm_intent: Optional[str] = None,
    state: Optional[ConversationState] = None,
    session_product: Optional[Dict[str, Any]] = None,
) -> str:
    """Fusion : local gagne sur meta/faq/topic/search vs focus session erroné."""
    local = classify_local(text, state=state, session_product=session_product)
    llm_mapped = map_llm_intent(llm_intent or "other")

    # Priorité absolue anti-focus collant
    if local in (
        INTENT_META,
        INTENT_FAQ,
        INTENT_GREETING,
        INTENT_NEW_SEARCH,
        INTENT_TOPIC_SWITCH,
        INTENT_ORDINAL,
    ):
        return local
    if local == INTENT_ABOUT_ACTIVE:
        return local
    # Si LLM dit product_search mais message meta/faq raté par local
    if llm_mapped in NO_CATALOG_INTENTS:
        return llm_mapped
    if llm_mapped == INTENT_NEW_SEARCH:
        return INTENT_NEW_SEARCH
    if llm_mapped == INTENT_ABOUT_ACTIVE and session_product:
        return INTENT_ABOUT_ACTIVE
    return local if local != INTENT_OTHER else llm_mapped


def should_keep_session_focus(
    intent: str,
    *,
    session_product: Optional[Dict[str, Any]],
    user_text: str,
) -> bool:
    """
    Règle critique : product_search / topic_switch / meta / faq
    ne doivent PAS conserver le product_slug de session.
    """
    if not session_product:
        return False
    if intent in (
        INTENT_NEW_SEARCH,
        INTENT_TOPIC_SWITCH,
        INTENT_META,
        INTENT_FAQ,
        INTENT_GREETING,
        INTENT_REJECTION,
        INTENT_LIST_CATEGORIES,
        INTENT_LIST_SHOPS,
        INTENT_SHOPS_BY_CITY,
        INTENT_SHOP_INFO,
        "product_search",
        "list_categories",
        "list_shops",
        "shops_by_city",
        "shop_info",
        "greeting",
        "identity",
        "help",
        "rejection",
    ):
        return False
    if intent in (INTENT_ABOUT_ACTIVE, "product_focus"):
        return True
    if intent == INTENT_EXPLAIN:
        # explain générique (GTA) : pas le focus robe
        new_type = extract_product_type(user_text)
        if new_type:
            prev = extract_product_type(session_product.get("name") or "")
            if prev and not types_compatible(new_type, prev):
                return False
            if not prev and new_type not in _norm(session_product.get("name") or ""):
                return False
        return True
    # name of product explicitly in message
    name = _norm(session_product.get("name") or "")
    if name and name in _norm(user_text):
        return True
    return False


def should_call_catalog(intent: str) -> bool:
    return intent in CATALOG_INTENTS and intent not in NO_CATALOG_INTENTS


def should_show_cards(intent: str, *, has_matches: bool) -> bool:
    if not has_matches:
        return False
    if intent in NO_CATALOG_INTENTS or intent in (INTENT_ABOUT_ACTIVE, INTENT_ORDINAL, INTENT_META, INTENT_FAQ):
        # about_active / ordinal : réponse texte ; cartes optionnelles seulement si new_search
        return False
    return intent in (
        INTENT_NEW_SEARCH,
        INTENT_REFINE,
        INTENT_TOPIC_SWITCH,
        "product_search",
        INTENT_EXPLAIN,
    )


def apply_state_transition(
    state: ConversationState,
    *,
    intent: str,
    session_product: Optional[Dict[str, Any]],
    user_text: str,
    presented: Optional[List[Dict[str, Any]]] = None,
) -> ConversationState:
    state.intent = intent
    if intent in (INTENT_NEW_SEARCH, INTENT_TOPIC_SWITCH):
        state.active_product = None
        state.focus_cleared = True
        state.topic = extract_product_type(user_text)
        if intent == INTENT_TOPIC_SWITCH:
            state.search_criteria = {
                "type": extract_product_type(user_text),
                "brand": None,
                "budget": None,
                "city": None,
                "rejected": list(state.search_criteria.get("rejected") or []),
            }
        else:
            crit = dict(state.search_criteria)
            crit["type"] = extract_product_type(user_text) or crit.get("type")
            state.search_criteria = crit
    elif intent == INTENT_ABOUT_ACTIVE and session_product:
        state.active_product = {
            "id": session_product.get("id"),
            "slug": session_product.get("slug"),
            "name": session_product.get("name"),
            "shop_id": session_product.get("shop_id"),
            "price": session_product.get("price"),
        }
        state.focus_cleared = False
    elif intent in NO_CATALOG_INTENTS:
        # ne touche pas active_product inutilement sauf meta longue session
        pass
    if presented:
        state.last_presented_products = presented[:12]
    return state


def chat_intent_for_router(unified: str) -> str:
    """Mappe vers les branches existantes de chat.py."""
    return {
        INTENT_GREETING: "greeting",
        INTENT_META: "identity",
        INTENT_FAQ: "help",
        INTENT_REJECTION: "rejection",
        INTENT_LIST_CATEGORIES: "list_categories",
        INTENT_LIST_SHOPS: "list_shops",
        INTENT_SHOPS_BY_CITY: "shops_by_city",
        INTENT_SHOP_INFO: "shop_info",
        INTENT_EXPLAIN: "product_explain",
        INTENT_NEW_SEARCH: "product_search",
        INTENT_TOPIC_SWITCH: "product_search",
        INTENT_REFINE: "product_search",
        INTENT_ABOUT_ACTIVE: "product_focus",
        INTENT_ORDINAL: "product_focus",
        INTENT_OTHER: "other",
    }.get(unified, "other")
