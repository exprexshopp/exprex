"""Contexte conversationnel messagerie Exprex.

Fonctions pures : critères, changement de sujet, références ordinales,
refus, déclenchement des cartes. Aucune donnée inventée.
"""
from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Optional

PRODUCT_TYPES = [
    "ordinateur portable",
    "ordinateur",
    "laptop",
    "telephone",
    "téléphone",
    "smartphone",
    "onduleur",
    "ssd",
    "hdd",
    "tablette",
    "imprimante",
    "ecran",
    "écran",
]

BRANDS = [
    "hp", "dell", "lenovo", "asus", "acer", "apple", "samsung",
    "xiaomi", "tecno", "infinix", "huawei", "toshiba", "msi",
]

TOPIC_SWITCH = re.compile(
    r"\b(finalement|plut[oô]t|en fait|change(?:r)?|autre chose|je pr[eé]f[eè]re)\b",
    re.I,
)

SEARCH_INTENT = re.compile(
    r"\b(je cherche|cherche|propose(?:-moi| moi)?|montre(?:-moi| moi)?|"
    r"alternatives?|disponibles?|quels? produits|recommande|budget)\b",
    re.I,
)

NO_CARD = re.compile(
    r"^(bonjour|salut|hello|merci|ok|d'accord|dac)\b|"
    r"\b(comment fonctionne|à quoi sert|a quoi sert|diff[eé]rence|"
    r"qu'est-ce|c'est quoi|quel est le prix|le prix du|"
    r"livraison|horaires?)\b",
    re.I,
)

ORDINAL = {
    "premier": 1, "1er": 1, "1ère": 1, "premiere": 1, "première": 1,
    "deuxieme": 2, "deuxième": 2, "2e": 2, "2ème": 2,
    "troisieme": 3, "troisième": 3, "3e": 3, "3ème": 3,
    "quatrieme": 4, "quatrième": 4, "4e": 4,
    "cinquieme": 5, "cinquième": 5, "5e": 5,
}

REFUSAL = re.compile(
    r"\b(non|pas celui|pas ça|pas ca|trop cher|autre|refuse|je ne veux pas)\b",
    re.I,
)

BUDGET_RE = re.compile(
    r"(\d[\d\s.]{2,})\s*(?:fcfa|f\s*cfa|cfa|xof)?",
    re.I,
)
BUDGET_HINT = re.compile(r"budget|maximum|max|moins de|pas plus|ne d[eé]passe", re.I)


def _norm(s: str) -> str:
    return (s or "").strip().lower()


def extract_budget(text: str) -> Optional[float]:
    if not text:
        return None
    has_hint = bool(BUDGET_HINT.search(text)) or "fcfa" in text.lower() or "cfa" in text.lower()
    if not has_hint and not re.search(r"\d{4,}", text):
        return None
    if not has_hint:
        return None
    m = BUDGET_RE.search(text.replace("\u00a0", " "))
    if not m:
        return None
    raw = re.sub(r"[^\d]", "", m.group(1))
    if not raw:
        return None
    try:
        val = float(raw)
    except ValueError:
        return None
    if val < 1000:
        return None
    return val


def extract_type(text: str) -> Optional[str]:
    t = _norm(text)
    for name in sorted(PRODUCT_TYPES, key=len, reverse=True):
        if name in t:
            if name in ("laptop", "ordinateur portable"):
                return "ordinateur portable"
            if name in ("telephone", "téléphone", "smartphone"):
                return "téléphone"
            return name
    return None


def extract_brand(text: str) -> Optional[str]:
    t = _norm(text)
    for b in BRANDS:
        if re.search(rf"\b{re.escape(b)}\b", t):
            return b.upper() if b != "apple" else "Apple"
    return None


def is_topic_switch(text: str) -> bool:
    return bool(TOPIC_SWITCH.search(text or ""))


def should_show_cards(text: str, *, has_ordinal: bool = False) -> bool:
    """Cartes seulement pour une recherche / découverte / comparaison."""
    t = (text or "").strip()
    if not t or has_ordinal:
        return False
    if NO_CARD.search(t) and not SEARCH_INTENT.search(t):
        return False
    if SEARCH_INTENT.search(t) or extract_type(t):
        if re.search(
            r"\b(prix du|à quoi sert|a quoi sert|diff[eé]rence|comment fonctionne)\b",
            t,
            re.I,
        ):
            return False
        return True
    return False


def ordinal_index(text: str) -> Optional[int]:
    t = _norm(text)
    for word, n in ORDINAL.items():
        if word in t:
            return n
    m = re.search(r"\b([1-5])\s*(?:e|er|ème|eme)?\s+produit\b", t)
    if m:
        return int(m.group(1))
    return None


def last_presented_products(messages: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    for m in reversed(messages or []):
        raw = m.get("rich_json")
        if not raw:
            continue
        try:
            data = json.loads(raw) if isinstance(raw, str) else raw
        except Exception:
            continue
        if isinstance(data, dict) and data.get("type") == "product_cards":
            items = data.get("products") or []
            if isinstance(items, list):
                return items
    return []


def resolve_ordinal(text: str, messages: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    n = ordinal_index(text)
    if not n:
        return None
    products = last_presented_products(messages)
    if 1 <= n <= len(products):
        return products[n - 1]
    return None


def _extract_city(text: str) -> Optional[str]:
    m = re.search(
        r"\b(?:à|a|vers|pour)\s+([A-ZÉÈÊ][\w\-]+(?:\s+[A-ZÉÈÊ][\w\-]+)?)",
        text or "",
    )
    if m:
        return m.group(1).strip()
    return None


def derive_criteria(messages: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Rejoue les messages acheteur. Un changement de sujet remet les critères à zéro."""
    criteria: Dict[str, Any] = {
        "product_type": None,
        "brand": None,
        "budget_max": None,
        "city": None,
        "rejected": [],
    }
    for m in messages or []:
        role = m.get("sender_role") or m.get("role")
        if role not in ("buyer", "user"):
            continue
        text = m.get("content") or ""
        if is_topic_switch(text):
            criteria = {
                "product_type": extract_type(text),
                "brand": extract_brand(text),
                "budget_max": extract_budget(text),
                "city": _extract_city(text) or None,
                "rejected": [],
            }
            continue
        ptype = extract_type(text)
        if ptype:
            criteria["product_type"] = ptype
        brand = extract_brand(text)
        if brand:
            criteria["brand"] = brand
        budget = extract_budget(text)
        if budget:
            criteria["budget_max"] = budget
        city = _extract_city(text)
        if city:
            criteria["city"] = city
        if REFUSAL.search(text):
            presented = last_presented_products(messages)
            name = presented[0].get("name") if presented else None
            if name and name not in criteria["rejected"]:
                criteria["rejected"].append(name)
    return criteria


def build_llm_history(messages: List[Dict[str, Any]], current_user_text: str) -> List[Dict[str, str]]:
    """Historique unique. N'inclut pas le message courant.
    system exclus ; vendeur = assistant annoté.
    """
    hist: List[Dict[str, str]] = []
    current = (current_user_text or "").strip()
    for m in messages or []:
        role = m.get("sender_role") or ""
        content = (m.get("content") or "").strip()
        if not content or role == "system":
            continue
        if role == "buyer":
            hist.append({"role": "user", "content": content})
        elif role == "ai":
            hist.append({"role": "assistant", "content": content})
        elif role == "seller":
            hist.append({"role": "assistant", "content": f"[Vendeur] {content}"})
    if hist and hist[-1]["role"] == "user" and hist[-1]["content"] == current:
        hist.pop()
    return hist


def build_system_prompt(
    *,
    shop_name: Optional[str],
    custom_instructions: Optional[str],
    context_json: Optional[str],
    criteria: Dict[str, Any],
    focused_product: Optional[Dict[str, Any]],
    catalog_lines: List[str],
) -> str:
    parts = [
        f"Tu es l'assistant de la boutique {shop_name or 'Exprex'}.",
        "Réponds en français, court et utile.",
        "Ne jamais inventer un prix, un stock, une marque, une promo ou une info boutique.",
        "Utilise uniquement le catalogue fourni.",
        "Tiens compte de tout l'historique, y compris les messages du vendeur.",
        "Ne redemande pas une information déjà donnée (budget, marque, ville, type).",
    ]
    if criteria.get("product_type"):
        parts.append(f"Recherche en cours : {criteria['product_type']}.")
    if criteria.get("brand"):
        parts.append(f"Marque demandée : {criteria['brand']}.")
    if criteria.get("budget_max"):
        parts.append(f"Budget maximum : {int(criteria['budget_max'])} FCFA.")
    if criteria.get("city"):
        parts.append(f"Ville évoquée : {criteria['city']}.")
    if criteria.get("rejected"):
        parts.append("Ne pas reproposer : " + ", ".join(criteria["rejected"]) + ".")
    if focused_product:
        parts.append(
            "Produit identifié par référence : "
            f"{focused_product.get('name')} — répondre sur CE produit, sans en inventer un autre."
        )
    if custom_instructions:
        parts.append("Instructions vendeur : " + custom_instructions.strip()[:1500])
    if context_json:
        parts.append("Contexte boutique : " + str(context_json)[:1500])
    if catalog_lines:
        parts.append("Catalogue pertinent :\n" + "\n".join(catalog_lines[:12]))
    else:
        parts.append(
            "Aucun produit du catalogue ne correspond. Dis-le clairement et demande une précision."
        )
    return " ".join(parts[:6]) + "\n" + "\n".join(parts[6:])


def filter_catalog(
    products: List[Dict[str, Any]], criteria: Dict[str, Any], limit: int = 6
) -> List[Dict[str, Any]]:
    rejected = {_norm(n) for n in (criteria.get("rejected") or [])}
    out: List[Dict[str, Any]] = []
    ptype = _norm(criteria.get("product_type") or "")
    brand = _norm(criteria.get("brand") or "")
    budget = criteria.get("budget_max")
    for p in products or []:
        name = _norm(p.get("name") or "")
        if name in rejected:
            continue
        blob = " ".join(
            _norm(str(p.get(k) or ""))
            for k in ("name", "category", "brand", "description")
        )
        if ptype:
            key = "ordinateur" if "ordinateur" in ptype else ptype
            if key not in blob and ptype not in blob:
                continue
        if brand and brand not in blob and brand not in _norm(str(p.get("brand") or "")):
            continue
        if budget is not None:
            try:
                price = float(p.get("price") or 0)
            except (TypeError, ValueError):
                continue
            if price <= 0 or price > float(budget):
                continue
        out.append(p)
        if len(out) >= limit:
            break
    return out


def product_card_payload(products: List[Dict[str, Any]]) -> Optional[str]:
    if not products:
        return None
    safe = []
    for p in products:
        safe.append({
            "id": p.get("id"),
            "slug": p.get("slug"),
            "name": p.get("name"),
            "price": p.get("price"),
            "image": p.get("image") or p.get("image_url"),
            "in_stock": p.get("in_stock", True),
            "shop_name": p.get("shop_name"),
        })
    return json.dumps({"type": "product_cards", "products": safe}, ensure_ascii=False)
