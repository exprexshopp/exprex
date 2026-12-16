"""LLM OpenAI : classification d'intention + réponses conversationnelles."""

from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Optional

from openai import AsyncOpenAI

from app.config import settings
from app.services.context import mock_reply

_client: Optional[AsyncOpenAI] = None

VALID_INTENTS = {
    "greeting",
    "identity",
    "rejection",
    "help",
    "list_categories",
    "list_shops",
    "shop_info",
    "shops_by_city",
    "product_search",
    "product_focus",
    "product_explain",
    "other",
}


def _get_client() -> AsyncOpenAI:
    global _client
    if _client is None:
        _client = AsyncOpenAI(
            api_key=settings.OPENAI_API_KEY or "sk-missing",
            base_url=settings.OPENAI_BASE_URL or "https://api.openai.com/v1",
        )
    return _client


def _extract_json(text: str) -> Optional[dict]:
    if not text:
        return None
    text = text.strip()
    try:
        data = json.loads(text)
        if isinstance(data, dict):
            return data
    except Exception:
        pass
    m = re.search(r"\{[\s\S]*\}", text)
    if not m:
        return None
    try:
        data = json.loads(m.group(0))
        return data if isinstance(data, dict) else None
    except Exception:
        return None


def _heuristic_intent(message: str) -> Dict[str, Any]:
    """Fallback sans LLM (mock / erreur)."""
    from app.services.context import _norm

    msg = _norm(message or "")
    out: Dict[str, Any] = {
        "intent": "other",
        "query": None,
        "shop_hint": None,
        "city_hint": None,
        "product_hint": None,
        "budget": None,
        "wants_products": False,
    }
    if any(w in msg for w in ("bonjour", "salut", "hello", "bonsoir", "hey")) and len(msg) < 40:
        out["intent"] = "greeting"
        return out
    if any(w in msg for w in ("qui es tu", "qui etes", "c'est quoi exprex", "aide moi")):
        out["intent"] = "identity"
        return out
    if any(w in msg for w in ("j'en veux pas", "jen veux pas", "pas de produit", "laisse tomber")):
        out["intent"] = "rejection"
        return out
    if any(w in msg for w in ("categorie", "categories", "catégorie", "catégories")):
        out["intent"] = "list_categories"
        return out
    if any(w in msg for w in ("boutique", "boutiques", "vendeur", "vendeurs")):
        cities = (
            "douala", "yaounde", "yaoundé", "garoua", "bafoussam", "bamenda",
            "limbe", "kribi", "ngaoundere", "maroua", "ebolowa", "bertoua",
        )
        for c in cities:
            if c in msg:
                out["intent"] = "shops_by_city"
                out["city_hint"] = c
                return out
        if any(w in msg for w in ("info", "infos", "résumé", "resume", "parle", "propos de")):
            out["intent"] = "shop_info"
            # tentative extract after "boutique"
            m = re.search(r"boutique\s+([a-z0-9 \-]{2,40})", msg)
            if m:
                out["shop_hint"] = m.group(1).strip()
            return out
        out["intent"] = "list_shops"
        return out
    if any(w in msg for w in ("a quoi sert", "à quoi sert", "c'est quoi", "qu'est ce que", "quest ce que")):
        # Exprex plateforme vs produit
        if "exprex" in msg:
            out["intent"] = "help"
            return out
        out["intent"] = "product_explain"
        out["query"] = message
        out["wants_products"] = True
        return out
    if any(
        w in msg
        for w in (
            "llm", "modèle ia", "modele ia", "language de programmation",
            "langage de programmation", "conception", "sécuris", "securis",
        )
    ):
        out["intent"] = "identity"
        return out
    if any(w in msg for w in ("livraison", "combien de ville", "combien de boutique")):
        out["intent"] = "help"
        return out
    # Recherche produit seulement si signal produit clair
    productish = any(
        w in msg
        for w in (
            "robe", "pc", "ordinateur", "laptop", "computer", "telephone",
            "téléphone", "parfum", "talon", "cherche", "propose", "montre",
            "budget", "gaming", "gta", "smartphone", "ssd", "imprimante",
        )
    )
    if productish:
        out["intent"] = "product_search"
        out["query"] = message
        out["wants_products"] = True
        return out
    out["intent"] = "other"
    out["query"] = message
    out["wants_products"] = False
    return out


async def classify_intent(
    *,
    user_message: str,
    categories: Optional[List[str]] = None,
    shop_names: Optional[List[str]] = None,
    cities: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """
    Classifie l'intention utilisateur en JSON strict.
    Pas de prose : uniquement un objet intention pour router le backend.
    """
    if settings.LLM_MOCK or not settings.OPENAI_API_KEY:
        return _heuristic_intent(user_message)

    cats = ", ".join((categories or [])[:30]) or "(inconnues)"
    shops = ", ".join((shop_names or [])[:40]) or "(inconnues)"
    cities_s = ", ".join((cities or [])[:20]) or "(inconnues)"

    system = f"""Tu es un classifieur d'intention pour Exprex (marketplace Cameroun).
Réponds UNIQUEMENT avec un JSON valide, sans markdown, sans texte autour.

Schéma:
{{
  "intent": one of {sorted(VALID_INTENTS)},
  "query": string|null,
  "shop_hint": string|null,
  "city_hint": string|null,
  "product_hint": string|null,
  "budget": number|null,
  "wants_products": boolean
}}

Règles intent:
- greeting: salutations seules
- identity: qui es-tu, rôle de l'assistant
- rejection: refus des suggestions précédentes sans nouveau besoin
- help: comment ça marche sur Exprex
- list_categories: demande la liste des catégories (même avec fautes / dialecte)
- list_shops: liste des boutiques / vendeurs (sans ville ni nom précis)
- shops_by_city: boutiques dans une ville (ex. Maroua, Douala)
- shop_info: infos / résumé sur UNE boutique nommée
- product_search: cherche des articles (robe, pc, budget…)
- product_focus: parle du produit déjà consulté sur la fiche
- product_explain: "à quoi sert X", définition / usage - répondre d'abord, puis lier au catalogue si pertinent
- other: hors cadre ou ambigu

Contexte catalogue:
Catégories: {cats}
Boutiques: {shops}
Villes présentes: {cities_s}

Extrais shop_hint / city_hint / product_hint / budget quand c'est clair.
wants_products=true seulement si l'utilisateur veut voir des articles.
"""

    try:
        client = _get_client()
        resp = await client.chat.completions.create(
            model=settings.OPENAI_MODEL,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user_message},
            ],
            temperature=0.1,
            max_tokens=220,
        )
        raw = (resp.choices[0].message.content or "").strip()
        data = _extract_json(raw) or {}
        intent = str(data.get("intent") or "other").strip().lower()
        if intent not in VALID_INTENTS:
            intent = "other"
        return {
            "intent": intent,
            "query": data.get("query") or user_message,
            "shop_hint": data.get("shop_hint"),
            "city_hint": data.get("city_hint"),
            "product_hint": data.get("product_hint"),
            "budget": data.get("budget"),
            "wants_products": bool(data.get("wants_products")),
        }
    except Exception as e:
        print(f"[llm] classify_intent error: {e}")
        return _heuristic_intent(user_message)


async def generate_reply(
    *,
    system_prompt: str,
    history: List[Dict[str, str]],
    user_message: str,
    products_for_mock: Optional[list] = None,
    focused_product: Optional[dict] = None,
) -> str:
    if settings.LLM_MOCK or not settings.OPENAI_API_KEY:
        return mock_reply(
            user_message,
            products_for_mock or [],
            focused_product=focused_product,
        )

    messages = [{"role": "system", "content": system_prompt}]
    for m in history[-settings.MAX_HISTORY_MESSAGES :]:
        role = m.get("role") if m.get("role") in ("user", "assistant") else "user"
        content = (m.get("content") or "").strip()
        if content:
            messages.append({"role": role, "content": content})
    messages.append({"role": "user", "content": user_message})

    try:
        client = _get_client()
        resp = await client.chat.completions.create(
            model=settings.OPENAI_MODEL,
            messages=messages,
            temperature=min(settings.LLM_TEMPERATURE, 0.35),
            max_tokens=settings.LLM_MAX_TOKENS,
        )
        text = (resp.choices[0].message.content or "").strip()
        return text or "Je n'ai pas pu formuler de réponse. Reformulez votre question."
    except Exception as e:
        print(f"[llm] generate_reply error: {e}")
        return mock_reply(
            user_message,
            products_for_mock or [],
            focused_product=focused_product,
        )


async def explain_then_catalog(
    *,
    user_message: str,
    matched_products: List[dict],
) -> str:
    """Répond à une question d'usage/définition, puis rattache le catalogue si pertinent."""
    names = []
    for p in (matched_products or [])[:5]:
        price = p.get("price")
        shop = p.get("shop_name") or ""
        line = f"- {p.get('name')} : {price} FCFA"
        if shop:
            line += f" ({shop})"
        names.append(line)
    catalog_block = "\n".join(names) if names else "(aucun article catalogue proche)"

    system = f"""Tu es l'assistant shopping Exprex (Cameroun).
1) Réponds d'abord clairement à la question (usage, définition) en 2-4 phrases max, français simple.
2) Ensuite, si des articles catalogue sont listés, ajoute une courte phrase du type
   "Sur Exprex, vous pouvez regarder :" puis les lignes fournies telles quelles.
3) Interdictions: pas de tiret long (-), pas de mention stock, pas d'URL, pas d'invention de prix hors liste.

Articles catalogue proches:
{catalog_block}
"""
    if settings.LLM_MOCK or not settings.OPENAI_API_KEY:
        base = "Voici une explication simple, puis les articles disponibles sur Exprex si pertinents."
        if names:
            return base + "\n" + "\n".join(names)
        return base

    try:
        client = _get_client()
        resp = await client.chat.completions.create(
            model=settings.OPENAI_MODEL,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user_message},
            ],
            temperature=0.3,
            max_tokens=400,
        )
        return (resp.choices[0].message.content or "").strip()
    except Exception as e:
        print(f"[llm] explain_then_catalog error: {e}")
        if names:
            return "Voici les articles liés sur Exprex :\n" + "\n".join(names)
        return "Je peux vous expliquer et chercher l'article sur le catalogue. Précisez le nom du produit."
