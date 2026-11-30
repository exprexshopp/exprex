"""Contexte LLM + recherche catalogue robuste + réponses structurées."""

from __future__ import annotations

import json
import re
import unicodedata
from typing import List, Optional, Tuple

from sqlalchemy.orm import Session

from app.config import settings
from app.models.catalog import CatalogSnapshot
from app.services import catalog_cache


def _norm(s: str) -> str:
    """Minuscules + suppression accents pour matching FR."""
    s = (s or "").lower().strip()
    s = unicodedata.normalize("NFD", s)
    return "".join(c for c in s if unicodedata.category(c) != "Mn")


def _parse_products(raw: Optional[str]) -> List[dict]:
    if not raw:
        return []
    try:
        data = json.loads(raw)
        return data if isinstance(data, list) else []
    except Exception:
        return []


def load_catalog_products(
    db: Session,
    *,
    shop_id: Optional[str] = None,
    limit: Optional[int] = None,
) -> List[dict]:
    """Charge le snapshot COMPLET (pas tronqué) pour la recherche."""
    scopes: List[str] = []
    if shop_id:
        scopes.append(f"shop:{shop_id}")
    scopes.append("marketplace")

    for scope in scopes:
        cached = catalog_cache.get(scope)
        if cached is not None:
            products = cached
            break
        snap = (
            db.query(CatalogSnapshot)
            .filter(CatalogSnapshot.scope == scope)
            .first()
        )
        if snap:
            products = _parse_products(snap.products_json)
            if products:
                catalog_cache.set(scope, products)
                break
    else:
        products = []

    if limit is not None:
        return products[:limit]
    return products


def find_product(
    products: List[dict],
    *,
    slug: Optional[str] = None,
    name: Optional[str] = None,
    price: Optional[float] = None,
) -> Optional[dict]:
    if not products:
        return None
    if slug:
        s = _norm(slug)
        for p in products:
            if _norm(p.get("slug") or "") == s or _norm(p.get("id") or "") == s:
                return p
    if name:
        n = _norm(name)
        candidates = [p for p in products if _norm(p.get("name") or "") == n]
        if price is not None and candidates:
            for p in candidates:
                try:
                    if abs(float(p.get("price") or 0) - float(price)) < 1:
                        return p
                except (TypeError, ValueError):
                    pass
        if candidates:
            return candidates[0]
        # partial name
        scored = []
        for p in products:
            pn = _norm(p.get("name") or "")
            if n and n in pn:
                try:
                    pr = float(p.get("price") or 0)
                except (TypeError, ValueError):
                    pr = 0
                bonus = 10 if price is not None and abs(pr - float(price)) < 1 else 0
                scored.append((len(n) + bonus, p))
        if scored:
            scored.sort(key=lambda x: -x[0])
            return scored[0][1]
    return None


def extract_price_from_text(text: str) -> Optional[float]:
    """Extrait un prix type 8500, 8 500, 8 500 FCFA."""
    if not text:
        return None
    # espaces insécables / fines
    t = text.replace("\u202f", " ").replace("\xa0", " ")
    m = re.search(r"(\d[\d\s]{0,12})\s*(?:fcfa|cfa|f\b)?", t, re.I)
    if not m:
        return None
    digits = re.sub(r"\D", "", m.group(1))
    if not digits:
        return None
    try:
        return float(digits)
    except ValueError:
        return None


def filter_products(products: List[dict], query: str, limit: int = 8) -> List[dict]:
    """Retourne uniquement des produits réellement pertinents. Liste vide si aucun match."""
    q = _norm(query or "")
    if not products or not q:
        return []

    tokens = [t for t in re.split(r"\W+", q) if len(t) > 1]
    stop = {
        "les", "des", "une", "pour", "avec", "dans", "sur", "cherche", "cherchee",
        "montre", "montrer", "veux", "voudrais", "quel", "quelle", "prix", "produit",
        "produits", "bonjour", "salut", "hello", "besoin", "interesse", "interessee",
        "conseillez", "conseiller", "propos", "sujet", "fcfa", "cfa", "article",
        "articles", "disponible", "dispo", "peut", "moi", "plus", "donne", "lien",
        "fiche", "voir", "avoir", "sont", "dans", "catalogue",
    }
    tokens = [t for t in tokens if t not in stop]
    # Synonymes FR marketplace
    synonyms = {
        "pc": ["ordinateur", "laptop", "portable", "workstation", "zbook"],
        "ordinateur": ["pc", "laptop", "portable", "workstation", "zbook"],
        "laptop": ["ordinateur", "pc", "portable", "zbook"],
        "electronique": ["electronique", "mobilite", "projecteur", "moniteur", "ssd", "wifi"],
        "gaming": ["manette", "ps3", "projecteur", "mp3"],
        "telephone": ["smartphone", "samsung", "xcover"],
        "phone": ["smartphone", "samsung"],
    }
    extra = []
    for tok in list(tokens):
        extra.extend(synonyms.get(tok, []))
    tokens = list(dict.fromkeys(tokens + extra))
    price_hint = extract_price_from_text(query)

    if not tokens and price_hint is None:
        return []

    scored: List[Tuple[float, dict]] = []
    for p in products:
        name = _norm(p.get("name") or "")
        cat = _norm(p.get("category") or "")
        desc = _norm(str(p.get("description") or ""))
        slug = _norm(p.get("slug") or "")
        shop = _norm(p.get("shop_name") or "")
        blob = f"{name} {cat} {desc} {slug} {shop}"
        score = 0.0
        for tok in tokens:
            if tok == name:
                score += 10
            elif name.startswith(tok) or tok in name.split():
                score += 6
            elif tok in name:
                # évite "pc" dans un mot long hors sujet
                score += 3 if len(tok) >= 3 else 0
            elif tok in cat:
                score += 4
            elif len(tok) >= 3 and tok in blob:
                score += 1
        if price_hint is not None:
            try:
                pr = float(p.get("price") or 0)
                diff = abs(pr - price_hint)
                if diff < 1:
                    score += 6
                elif price_hint and diff <= price_hint * 0.15:
                    score += 2
            except (TypeError, ValueError):
                pass
        if score > 0:
            scored.append((score, p))

    scored.sort(key=lambda x: -x[0])
    return [p for _, p in scored[:limit]]



    tokens = [t for t in re.split(r"\W+", q) if len(t) > 1]
    stop = {
        "les", "des", "une", "pour", "avec", "dans", "sur", "cherche", "cherchee",
        "montre", "montrer", "veux", "voudrais", "quel", "quelle", "prix", "produit",
        "produits", "bonjour", "salut", "hello", "besoin", "interesse", "interessee",
        "conseillez", "conseiller", "propos", "sujet", "fcfa", "cfa", "article",
        "articles", "disponible", "dispo", "peut", "moi", "plus", "donne",
    }
    tokens = [t for t in tokens if t not in stop]
    # Synonymes FR marketplace
    synonyms = {
        "pc": ["ordinateur", "laptop", "portable", "workstation", "zbook"],
        "ordinateur": ["pc", "laptop", "portable", "workstation", "zbook"],
        "laptop": ["ordinateur", "pc", "portable", "zbook"],
        "electronique": ["electronique", "mobilite", "projecteur", "moniteur", "ssd", "wifi"],
        "gaming": ["manette", "ps3", "projecteur", "mp3"],
        "telephone": ["smartphone", "samsung", "xcover"],
        "phone": ["smartphone", "samsung"],
    }
    extra = []
    for tok in list(tokens):
        extra.extend(synonyms.get(tok, []))
    tokens = list(dict.fromkeys(tokens + extra))
    price_hint = extract_price_from_text(query)

    scored: List[Tuple[float, dict]] = []
    for p in products:
        name = _norm(p.get("name") or "")
        blob = " ".join(
            _norm(str(p.get(k) or ""))
            for k in ("name", "description", "category", "shop_name", "slug")
        )
        score = 0.0
        for t in tokens:
            if t == name:
                score += 8
            elif name.startswith(t) or t in name:
                score += 4
            elif t in blob:
                score += 1
        if price_hint is not None:
            try:
                pr = float(p.get("price") or 0)
                diff = abs(pr - price_hint)
                if diff < 1:
                    score += 6
                elif diff <= price_hint * 0.15:
                    score += 2
            except (TypeError, ValueError):
                pass
        if score > 0:
            scored.append((score, p))

    scored.sort(key=lambda x: -x[0])
    if scored:
        return [p for _, p in scored[:limit]]
    return products[:limit]



def format_price_fr(price) -> str:
    try:
        n = float(price)
        if n == int(n):
            return f"{int(n)}"
        return f"{n:.0f}"
    except (TypeError, ValueError):
        return str(price or "")


def list_categories(products: List[dict]) -> List[str]:
    cats = []
    seen = set()
    for p in products:
        c = (p.get("category") or "").strip()
        if c and c not in seen:
            seen.add(c)
            cats.append(c)
    return cats


def product_card_dict(p: dict) -> dict:
    slug = p.get("slug") or p.get("id")
    return {
        "id": p.get("id"),
        "name": p.get("name"),
        "price": p.get("price"),
        "slug": slug,
        "image": p.get("image"),
        "shop_name": p.get("shop_name"),
        "category": p.get("category"),
        "in_stock": p.get("in_stock", True),
        "url": f"{settings.EXPREX_FRONTEND_URL}/product/{slug}" if slug else None,
    }


def build_rich_payload(
    *,
    focused: Optional[dict] = None,
    recommendations: Optional[List[dict]] = None,
) -> str:
    cards = []
    if focused:
        cards.append(product_card_dict(focused))
    for p in recommendations or []:
        pid = p.get("id") or p.get("slug")
        if focused and pid == (focused.get("id") or focused.get("slug")):
            continue
        cards.append(product_card_dict(p))
        if len(cards) >= 6:
            break
    return json.dumps({"type": "product_cards", "products": cards}, ensure_ascii=False)


def build_system_prompt(
    *,
    products: List[dict],
    shop_name: Optional[str] = None,
    product_focus: Optional[str] = None,
    focused_product: Optional[dict] = None,
    categories: Optional[List[str]] = None,
) -> str:
    ordered = list(products)
    if focused_product:
        fid = focused_product.get("id") or focused_product.get("slug")
        ordered = [focused_product] + [
            p for p in ordered if (p.get("id") or p.get("slug")) != fid
        ]

    lines = []
    for p in ordered[: settings.CATALOG_PROMPT_LIMIT]:
        stock = "en stock" if p.get("in_stock", True) else "rupture"
        price = p.get("price", 0)
        slug = p.get("slug") or p.get("id")
        shop = p.get("shop_name") or ""
        line = f"- id:{p.get('id')} | {p.get('name')} | {price} FCFA | {stock}"
        if shop:
            line += f" | boutique:{shop}"
        if p.get("category"):
            line += f" | cat:{p['category']}"
        if p.get("description"):
            line += f" | {str(p['description'])[:80]}"
        if slug:
            line += f" | slug:{slug}"
        lines.append(line)

    catalog = "\n".join(lines) if lines else "Catalogue vide : invite à parcourir le site."
    cats = ", ".join(categories or list_categories(products)[:12]) or "non listées"

    focus_block = ""
    if focused_product:
        fp = focused_product
        focus_block = f"""
=== PRODUIT CONSULTÉ (PRIORITÉ ABSOLUE) ===
Nom: {fp.get('name')}
Prix: {fp.get('price')} FCFA
Stock: {"en stock" if fp.get("in_stock", True) else "rupture"}
Boutique: {fp.get("shop_name") or "-"}
Catégorie: {fp.get("category") or "-"}
Description: {str(fp.get("description") or "")[:300]}
Slug: {fp.get("slug") or fp.get("id")}
Lien: {settings.EXPREX_FRONTEND_URL}/product/{fp.get("slug") or fp.get("id")}

Règle: réponds D'ABORD sur CE produit (prix exact, description, stock, boutique).
Ne dis JAMAIS qu'il n'existe pas s'il est listé ici. Alternatives seulement après, clairement séparées.
"""
    elif product_focus:
        focus_block = f"\nProduit demandé (slug): {product_focus}. Cherche-le dans le catalogue.\n"
    if shop_name:
        focus_block += f"Contexte boutique page: « {shop_name} ».\n"

    return f"""Tu es **Exprex AI Shopping**, assistant d'achat sur {settings.EXPREX_FRONTEND_URL}.

FORMAT DE RÉPONSE (obligatoire) :
1. 1–3 phrases claires en français.
2. Pour chaque produit recommandé, UNE ligne exacte :
   • Nom : prix FCFA (boutique)
   (le front affichera des cartes ; n'invente pas de long paragraphe par produit)
3. Pas de listes numérotées verbeuses. Pas de "bonne qualité" générique.
4. N'invente JAMAIS un prix, stock, nom ou boutique hors catalogue.
5. Si le PRODUIT CONSULTÉ est fourni : confirme-le d'abord avec son prix exact.
6. Si rien ne correspond : dis-le brièvement et propose 2–3 articles proches du catalogue.
7. Questions catégories → liste les catégories fournies.
8. Ne promets pas livraison/paiement hors infos catalogue.
9. INTERDICTION ABSOLUE : aucun lien URL, aucun markdown [texte](url), aucun caractère tiret long (—). Utilise ":" ou "-". Ne mentionne jamais le stock. Les fiches s’affichent en cartes séparées côté interface.
10. Si un PRODUIT CONSULTÉ est listé, ne dis JAMAIS qu’il est absent du catalogue.

Catégories connues : {cats}
{focus_block}
Catalogue (extrait à utiliser exclusivement) :
{catalog}
"""


def should_attach_product_cards(
    user_message: str,
    *,
    matched_products: Optional[List[dict]] = None,
    focused_product: Optional[dict] = None,
) -> bool:
    """
    Cartes ssi on recommande / présente des articles concrets.
    - Oui : intérêt produit, recherche, recommandation, matches catalogue
    - Non : salutations, pure navigation, questions hors catalogue
    """
    msg = _norm(user_message or "")
    if not msg:
        return False

    # Social / court
    if any(msg.strip() == w or msg.startswith(w + " ") for w in (
        "bonjour", "salut", "hello", "bonsoir", "hey", "merci", "thanks", "ok", "daccord",
    )) and len(msg) < 24:
        return False

    if focused_product:
        if any(w in msg for w in (
            "interesse", "conseille", "prix", "dispo", "disponible", "stock",
            "ce produit", "cet article", "propose", "similaire",
        )):
            return True

    if matched_products:
        if any(w in msg for w in (
            "cherche", "montre", "montrer", "veux", "voudrais", "propose", "recommande",
            "conseille", "robe", "talon", "produit", "article", "prix", "pc", "ordinateur",
            "chaussure", "parfum", "ensemble", "jupe", "haut", "ssd", "gaming", "electronique",
            "avoir", "quel", "quelle", "des ",
        )):
            return True
        # "propose moi des X" with matches
        if any(w in msg for w in ("propose", "recommande", "montre", "cherche")):
            return True

    return False


def products_mentioned_in_text(text: str, catalog: List[dict], limit: int = 6) -> List[dict]:
    """Retrouve les produits du catalogue explicitement cités dans une réponse texte."""
    if not text or not catalog:
        return []
    blob = _norm(text)
    found = []
    seen = set()
    # longer names first
    ranked = sorted(catalog, key=lambda p: len(str(p.get("name") or "")), reverse=True)
    for p in ranked:
        name = _norm(p.get("name") or "")
        slug = _norm(p.get("slug") or "")
        if len(name) < 3:
            continue
        key = p.get("id") or p.get("slug")
        if key in seen:
            continue
        if name in blob or (slug and slug.replace("-", " ") in blob):
            found.append(p)
            seen.add(key)
        if len(found) >= limit:
            break
    return found


def structured_matches_reply(matches: List[dict], *, query: str = "") -> str:
    """Liste catalogue courte, sans tiret cadratin ni mention de stock."""
    if not matches:
        return (
            "Je ne trouve pas d'article correspondant dans le catalogue. "
            "Essayez un autre mot-clé (ex. robe, talon, parfum) ou une catégorie."
        )
    lines = ["Voici ce que je trouve :"]
    for p in matches[:5]:
        shop = (p.get("shop_name") or "").strip()
        price = format_price_fr(p.get("price"))
        line = f"• {p.get('name')} : {price} FCFA"
        if shop:
            line += f" ({shop})"
        lines.append(line)
    return "\n".join(lines)





    # Intentions qui NE demandent PAS de cartes
    no_card = (
        "bonjour", "salut", "hello", "bonsoir", "hey", "merci", "thanks",
        "au revoir", "bye", "ok ", " okay", "daccord", "d'accord",
    )
    # message très court purement social
    tokens = [t for t in re.split(r"\W+", msg) if t]
    if len(tokens) <= 2 and any(w in msg for w in ("bonjour", "salut", "hello", "merci", "ok")):
        return False

    # Catégories / navigation sans demande produit
    cat_only = any(w in msg for w in ("categorie", "categories", "rayon", "rayons"))
    product_intent = any(
        w in msg
        for w in (
            "produit", "article", "robe", "talon", "prix", "combien", "dispo", "disponible",
            "stock", "montre", "montrer", "cherche", "cherchee", "veux", "voudrais",
            "conseille", "recommande", "similaire", "alternative", "propose", "option",
            "interesse", "interesse", "acheter", "commande", "fiche", "voir",
            "ssd", "ordinateur", "chaussure", "parfum", "ensemble", "jupe", "haut",
        )
    )
    if cat_only and not product_intent:
        return False

    if any(w in msg for w in ("vendeur", "vendeurs", "boutique", "boutiques")) and not product_intent:
        # "quelles boutiques" / "info vendeur" → pas de cartes produit
        return False

    if product_intent:
        return True
    # "je m'intéresse à X" / conseils
    if any(w in msg for w in ("interesse", "conseille", "que me", "ce produit", "cet article")):
        return True
    # matches catalogue forts + question ouverte
    if has_matches and any(w in msg for w in ("quoi", "quel", "quelle", "lesquels", "propose", "avoir")):
        return True
    return False



def strip_markdown_links(text: str) -> str:
    """Alias: nettoie liens + tirets cadratin + mentions stock."""
    return sanitize_assistant_text(text)


def sanitize_assistant_text(text: str) -> str:
    """
    Nettoyage obligatoire de toute réponse utilisateur :
    - aucun tiret cadratin / demi-cadratin (— –)
    - aucun lien markdown ni URL produit
    - aucune mention de stock
    - pas de phrase « cartes ci-dessous »
    """
    if not text:
        return text
    # Liens markdown [label](url)
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    # URLs
    text = re.sub(r"https?://[^\s\)]+", "", text)
    # Tirets typographiques interdits
    text = text.replace("\u2014", ":").replace("—", ":")
    text = text.replace("\u2013", "-").replace("–", "-")
    # Mentions stock
    text = re.sub(
        r"\s*\(\s*(en\s+stock|rupture(?:\s+de\s+stock)?)\s*\)",
        "",
        text,
        flags=re.I,
    )
    text = re.sub(r"\b(en stock|rupture de stock)\b", "", text, flags=re.I)
    # Phrase résiduelle
    text = re.sub(
        r"Les fiches sont disponibles sous forme de cartes ci-dessous\.?\s*",
        "",
        text,
        flags=re.I,
    )
    text = re.sub(r"[ \t]{2,}", " ", text)
    text = re.sub(r" *\n *", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    # Nettoyer " : :" éventuels
    text = re.sub(r":\s*:", ":", text)
    return text.strip()




def structured_focus_reply(focused: dict, alternatives: Optional[List[dict]] = None) -> str:
    """Réponse déterministe produit consulté (sans stock, sans tiret cadratin)."""
    name = focused.get("name") or "Cet article"
    price = format_price_fr(focused.get("price"))
    shop = (focused.get("shop_name") or "").strip()
    desc = (focused.get("description") or "").strip()
    lines = [f"{name} : {price} FCFA."]
    if shop:
        lines.append(f"Boutique : {shop}.")
    if desc:
        lines.append(desc[:160])
    fid = focused.get("id") or focused.get("slug")
    fname = _norm(focused.get("name") or "")
    fcat = _norm(focused.get("category") or "")
    clean_alts = []
    for a in alternatives or []:
        if (a.get("id") or a.get("slug")) == fid:
            continue
        an = _norm(a.get("name") or "")
        ac = _norm(a.get("category") or "")
        if fname and (fname in an or an in fname):
            clean_alts.append(a)
        elif fcat and ac and fcat == ac:
            clean_alts.append(a)
        if len(clean_alts) >= 3:
            break
    if clean_alts:
        lines.append("Options proches :")
        for a in clean_alts:
            lines.append(
                f"• {a.get('name')} : {format_price_fr(a.get('price'))} FCFA"
            )
    return "\n".join(lines)





def mock_reply(
    user_message: str,
    products: List[dict],
    focused_product: Optional[dict] = None,
) -> str:
    msg = _norm(user_message or "")

    if any(w in msg for w in ("categorie", "categories", "catégorie", "catégories")):
        cats = list_categories(products)
        if cats:
            return "Catégories disponibles :\n" + "\n".join(f"• {c}" for c in cats)
        return "Les catégories se synchronisent. Parcourez le catalogue sur Exprex."

    if focused_product:
        p = focused_product
        parts = [
            f"{p.get('name')} : {format_price_fr(p.get('price'))} FCFA.",
        ]
        if p.get("shop_name"):
            parts.append(f"Boutique : {p.get('shop_name')}.")
        if p.get("description"):
            parts.append(str(p.get("description"))[:180])
        slug = p.get("slug") or p.get("id")
        if slug:
            parts.append(f"Fiche : {settings.EXPREX_FRONTEND_URL}/product/{slug}")
        alts = filter_products(
            [x for x in products if (x.get("id") or x.get("slug")) != (p.get("id") or p.get("slug"))],
            p.get("name") or user_message,
            limit=3,
        )
        if alts:
            parts.append("Autres options proches :")
            for a in alts:
                parts.append(
                    f"• {a.get('name')} : {format_price_fr(a.get('price'))} FCFA"
                    + (f" ({a.get('shop_name')})" if a.get("shop_name") else "")
                )
        return "\n".join(parts)

    matched = filter_products(products, user_message, limit=4)

    if any(w in msg for w in ("bonjour", "salut", "hello", "bonsoir", "hey")):
        hint = ""
        if products:
            hint = f" Exemples : {', '.join(str(p.get('name')) for p in products[:3])}."
        return "Bonjour ! Je suis l'assistant Exprex. Indiquez un produit, une catégorie ou un budget." + hint

    if matched:
        lines = ["Voici ce que je trouve :"]
        for p in matched:
            line = f"• {p.get('name')} : {format_price_fr(p.get('price'))} FCFA"
            if p.get("shop_name"):
                line += f" ({p.get('shop_name')})"
            lines.append(line)
        return "\n".join(lines)

    if products:
        return (
            "Pas d'article exact pour cette recherche. "
            f"Suggestions : {', '.join(str(p.get('name')) for p in products[:3])}."
        )

    return "Catalogue pas encore synchronisé. Réessayez dans un instant ou parcourez Exprex."
