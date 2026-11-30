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



def _stem_fr(token: str) -> str:
    """Réduction simple FR : robes→robe, ordinateurs→ordinateur, pc inchangé."""
    t = token
    if len(t) > 4 and t.endswith("s"):
        t = t[:-1]
    if len(t) > 4 and t.endswith("x"):
        t = t[:-1]
    return t



def is_meta_or_social(text: str) -> bool:
    """Salutations, identité, politesse, refus vague : pas de recherche catalogue."""
    msg = _norm(text or "").strip()
    if not msg:
        return True
    if len(msg) < 3:
        return True
    social = (
        "bonjour", "salut", "hello", "bonsoir", "hey", "merci", "thanks",
        "ok", "daccord", "d'accord", "oui", "non", "yes", "no",
        "comment vas", "ca va", "ça va", "comment allez",
        "qui es tu", "qui etes", "tu es qui", "c'est quoi", "cest quoi",
        "comment tu marche", "comment ca marche", "comment ça marche", "aide moi",
        "t'es con", "tes con", "nul", "idiot", "aurevoir", "a plus",
    )
    if any(msg == w or msg.startswith(w + " ") or w in msg for w in social):
        return True
    # Refus / rejet sans nouveau besoin produit
    reject = (
        "j'en veux pas", "jen veux pas", "je n'en veux pas", "pas ca", "pas ça",
        "je veux pas", "nan", "nope", "laisse tomber", "autre chose",
    )
    if any(w in msg for w in reject) and not any(
        w in msg for w in ("robe", "talon", "pc", "ordinateur", "parfum", "chaussure")
    ):
        return True
    return False


def is_categories_intent(text: str) -> bool:
    """Ex: quel categories sont disponible, propose moi les categories, pas de produits."""
    msg = _norm(text or "")
    if not msg:
        return False
    has_cat = any(
        w in msg
        for w in (
            "categorie", "categories", "catégorie", "catégories", "rubrique", "rubriques",
        )
    )
    if not has_cat:
        return False
    # Si l'utilisateur veut explicitement des produits d'une catégorie nommée + "dans la categorie X"
    # on laisse la recherche produit si un nom de produit clair est présent.
    return True


def is_shops_intent(text: str) -> bool:
    """Ex: boutiques disponibles, quels vendeurs, liste des shops."""
    msg = _norm(text or "")
    if not msg:
        return False
    return any(
        w in msg
        for w in (
            "boutique", "boutiques", "vendeur", "vendeurs", "shop", "shops",
            "magasin", "magasins", "marchand", "marchands",
        )
    ) and not any(
        # "boutique X produit" reste une recherche produit
        w in msg
        for w in ("robe", "talon", "pc", "ordinateur", "parfum", "prix de", "montre moi")
    )


def is_rejection_intent(text: str) -> bool:
    msg = _norm(text or "")
    return any(
        w in msg
        for w in (
            "j'en veux pas", "jen veux pas", "je n'en veux pas", "pas de produit",
            "pas de produits", "sans produit", "sans produits", "pas ca", "pas ça",
            "je veux pas", "autre chose", "laisse tomber",
        )
    )



def build_shops_index(products: List[dict]) -> List[dict]:
    """Agrège les infos boutique uniques à partir du snapshot produits (données publiques)."""
    by_key: dict = {}
    for p in products or []:
        sid = p.get("shop_id") or p.get("shop_slug") or p.get("shop_name")
        if not sid:
            continue
        key = str(sid).lower()
        entry = by_key.get(key)
        if not entry:
            entry = {
                "shop_id": p.get("shop_id"),
                "shop_name": p.get("shop_name"),
                "shop_slug": p.get("shop_slug"),
                "shop_city": p.get("shop_city") or p.get("city"),
                "shop_location": p.get("shop_location") or p.get("location"),
                "shop_phone": p.get("shop_phone"),
                "shop_whatsapp": p.get("shop_whatsapp"),
                "shop_description": p.get("shop_description") or "",
                "shop_hours": p.get("shop_hours"),
                "shop_facebook": p.get("shop_facebook"),
                "shop_instagram": p.get("shop_instagram"),
                "product_count": 0,
                "categories": set(),
                "sample_products": [],
            }
            by_key[key] = entry
        entry["product_count"] += 1
        cat = (p.get("category") or "").strip()
        if cat:
            entry["categories"].add(cat)
        if len(entry["sample_products"]) < 5:
            entry["sample_products"].append(
                {
                    "name": p.get("name"),
                    "price": p.get("price"),
                    "slug": p.get("slug"),
                    "image": p.get("image"),
                }
            )
        # compléter champs manquants si un produit plus riche arrive
        for fld in (
            "shop_name", "shop_slug", "shop_city", "shop_location",
            "shop_phone", "shop_whatsapp", "shop_description",
            "shop_hours", "shop_facebook", "shop_instagram",
        ):
            if not entry.get(fld) and p.get(fld):
                entry[fld] = p.get(fld)

    out = []
    for e in by_key.values():
        e["categories"] = sorted(e["categories"])
        out.append(e)
    out.sort(key=lambda x: (x.get("shop_name") or "").lower())
    return out


def list_shops(products: List[dict], limit: int = 30) -> List[str]:
    """Noms de boutiques (compat)."""
    return [s.get("shop_name") for s in build_shops_index(products) if s.get("shop_name")][:limit]


def list_shop_cities(products: List[dict]) -> List[str]:
    seen = set()
    out = []
    for s in build_shops_index(products):
        c = (s.get("shop_city") or "").strip()
        if c and c.lower() not in seen:
            seen.add(c.lower())
            out.append(c)
    return out


def find_shops(
    products: List[dict],
    *,
    name_hint: Optional[str] = None,
    city_hint: Optional[str] = None,
    limit: int = 10,
) -> List[dict]:
    shops = build_shops_index(products)
    if not shops:
        return []
    scored = []
    nh = _norm(name_hint or "")
    ch = _norm(city_hint or "")
    for s in shops:
        score = 0.0
        sn = _norm(s.get("shop_name") or "")
        ss = _norm(s.get("shop_slug") or "")
        sc = _norm(s.get("shop_city") or "")
        sl = _norm(s.get("shop_location") or "")
        if nh:
            if nh == sn or nh in sn or sn in nh:
                score += 12
            elif nh in ss:
                score += 8
            else:
                for tok in nh.split():
                    if len(tok) > 2 and tok in sn:
                        score += 3
        if ch:
            if ch == sc or ch in sc or sc in ch:
                score += 10
            elif ch in sl:
                score += 6
            elif not nh:
                # filtre ville strict si pas de nom
                score -= 5
        if score > 0 or (not nh and not ch):
            scored.append((score if (nh or ch) else 1.0, s))
    if nh or ch:
        scored = [(sc, s) for sc, s in scored if sc > 0]
    scored.sort(key=lambda x: -x[0])
    return [s for _, s in scored[:limit]]


def format_shop_summary(shop: dict) -> str:
    """Résumé pro d'une boutique (données publiques uniquement)."""
    name = shop.get("shop_name") or "Boutique"
    lines = [f"{name}"]
    city = (shop.get("shop_city") or "").strip()
    loc = (shop.get("shop_location") or "").strip()
    if city or loc:
        lines.append(" · ".join(x for x in (city, loc) if x))
    desc = (shop.get("shop_description") or "").strip()
    if desc:
        short = desc[:220].rsplit(" ", 1)[0] if len(desc) > 220 else desc
        lines.append(short.rstrip(".,;") + ".")
    cats = shop.get("categories") or []
    if cats:
        lines.append("Catégories : " + ", ".join(cats[:8]))
    n = shop.get("product_count") or 0
    if n:
        lines.append(f"{n} article(s) listé(s) sur Exprex.")
    contact = []
    if shop.get("shop_phone"):
        contact.append(f"Tél. {shop['shop_phone']}")
    if shop.get("shop_whatsapp"):
        contact.append(f"WhatsApp {shop['shop_whatsapp']}")
    if contact:
        lines.append(" · ".join(contact))
    hours = (shop.get("shop_hours") or "").strip()
    if hours and hours not in ("{}", "null", "[]"):
        # hours may be JSON string
        try:
            import json as _json
            h = _json.loads(hours)
            if isinstance(h, dict):
                hours = ", ".join(f"{k}: {v}" for k, v in list(h.items())[:4])
        except Exception:
            pass
        if hours and len(hours) < 180:
            lines.append(f"Horaires : {hours}")
    return "\n".join(lines)


def format_shops_list(shops: List[dict], *, city: Optional[str] = None) -> str:
    if not shops:
        if city:
            return (
                f"Aucune boutique n'est listée à {city} dans le catalogue synchronisé. "
                "Essayez une autre ville (Douala, Yaoundé, Garoua…)."
            )
        return "Aucune boutique n'est encore synchronisée sur le catalogue."
    header = (
        f"Boutiques à {city} :"
        if city
        else "Boutiques présentes sur Exprex :"
    )
    lines = [header]
    for s in shops[:15]:
        name = s.get("shop_name") or "?"
        c = s.get("shop_city") or ""
        n = s.get("product_count") or 0
        line = f"• {name}"
        extra = []
        if c:
            extra.append(c)
        if n:
            extra.append(f"{n} article(s)")
        if extra:
            line += f" ({', '.join(extra)})"
        lines.append(line)
    lines.append("Demandez le nom d'une boutique pour un résumé détaillé.")
    return "\n".join(lines)



def filter_products(products: List[dict], query: str, limit: int = 8) -> List[dict]:
    """Produits pertinents uniquement. Liste vide si aucun match réel."""
    q = _norm(query or "")
    if not products or not q:
        return []

    raw_tokens = [t for t in re.split(r"\W+", q) if len(t) > 1]
    stop = {
        "les", "des", "une", "pour", "avec", "dans", "sur", "cherche", "cherchee",
        "montre", "montrer", "veux", "voudrais", "quel", "quelle", "quels", "quelles",
        "prix", "produit", "produits", "bonjour", "salut", "hello", "besoin",
        "interesse", "interessee", "conseillez", "conseiller", "propos", "propose",
        "sujet", "fcfa", "cfa", "article", "articles", "disponible", "dispo",
        "disponibles", "peut", "moi", "plus", "donne", "lien", "fiche", "voir", "avoir", "sont",
        "catalogue", "recommande", "recommander", "trouve", "trouver", "pres",
        "chez", "vers", "entre", "aussi", "tres", "bien", "tout", "tous",
        "categorie", "categories", "categorie", "pas", "rien", "aucun", "aucune",
        "boutique", "boutiques", "vendeur", "vendeurs", "liste", "listes",
        "jen", "veux", "nan", "non", "svp", "sil", "plait", "s'il",
    }
    tokens = [t for t in raw_tokens if t not in stop]
    # stems + pluriels
    stems = list(dict.fromkeys([_stem_fr(t) for t in tokens] + tokens))

    synonyms = {
        "pc": ["ordinateur", "laptop", "portable", "workstation", "zbook", "notebook"],
        "ordinateur": ["pc", "laptop", "portable", "workstation", "zbook", "notebook"],
        "laptop": ["ordinateur", "pc", "portable", "zbook", "notebook"],
        "portable": ["ordinateur", "laptop", "pc", "zbook"],
        "electronique": ["mobilite", "projecteur", "moniteur", "ssd", "wifi", "manette"],
        "tech": ["electronique", "mobilite", "ordinateur", "laptop", "ssd"],
        "gaming": ["manette", "ps3", "projecteur", "mp3", "led"],
        "telephone": ["smartphone", "samsung", "xcover"],
        "phone": ["smartphone", "samsung"],
        "vetement": ["mode", "robe", "ensemble", "jogging", "haut", "jupe"],
        "vetements": ["mode", "robe", "ensemble", "jogging", "haut", "jupe"],
        "habit": ["mode", "robe", "ensemble", "jogging"],
        "habits": ["mode", "robe", "ensemble", "jogging"],
        "chaussure": ["talon", "babouche", "chaussures"],
        "parfum": ["brume", "cosmetic"],
        "beaute": ["cosmetic", "parfum", "masque", "lait", "savon"],
    }
    expanded = list(stems)
    for tok in list(stems):
        expanded.extend(synonyms.get(tok, []))
        # stem of synonym keys
        for k, vals in synonyms.items():
            if tok == k or _stem_fr(tok) == k:
                expanded.extend(vals)
    tokens = list(dict.fromkeys(expanded))
    price_hint = extract_price_from_text(query)

    if not tokens and price_hint is None:
        return []

    # Filtre ville éventuel (douala, garoua, yaounde…)
    city_hint = None
    for t in raw_tokens:
        if t in {
            "douala", "yaounde", "yaoundé", "garoua", "bafoussam", "bamenda",
            "limbe", "kribi", "ngaoundere", "maroua", "ebolowa", "bertoua",
        }:
            city_hint = t
            break

    scored: List[Tuple[float, dict]] = []
    for p in products:
        name = _norm(p.get("name") or "")
        cat = _norm(p.get("category") or "")
        desc = _norm(str(p.get("description") or ""))
        slug = _norm(p.get("slug") or "")
        shop = _norm(p.get("shop_name") or "")
        city = _norm(p.get("shop_city") or p.get("city") or "")
        loc = _norm(p.get("shop_location") or p.get("location") or "")
        blob = f"{name} {cat} {desc} {slug} {shop} {city} {loc}"
        score = 0.0

        if city_hint and city:
            if city_hint in city or city in city_hint:
                score += 5
            else:
                # ville demandée mais produit ailleurs : pénalité forte
                score -= 3

        for tok in tokens:
            if not tok:
                continue
            st = _stem_fr(tok)
            if tok == name or st == name:
                score += 12
            elif name.startswith(st) or st.startswith(name[: max(3, len(name))]):
                score += 7
            elif st in name.split() or tok in name.split():
                score += 8
            elif len(st) >= 3 and st in name:
                score += 5
            elif len(st) >= 3 and st in cat:
                score += 5
            elif len(st) >= 4 and st in desc:
                score += 3
            elif len(st) >= 3 and st in blob:
                score += 1

        if price_hint is not None:
            try:
                pr = float(p.get("price") or 0)
                diff = abs(pr - price_hint)
                if diff < 1:
                    score += 8
                elif price_hint and diff <= max(500, price_hint * 0.15):
                    score += 2
            except (TypeError, ValueError):
                pass

        if score >= 3:
            scored.append((score, p))

    scored.sort(key=lambda x: -x[0])
    return [p for _, p in scored[:limit]]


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
        "shop_city": p.get("shop_city") or p.get("city"),
        "shop_location": p.get("shop_location") or p.get("location"),
        "category": p.get("category"),
        "url": f"{settings.EXPREX_FRONTEND_URL}/product/{slug}" if slug else None,
    }


def build_rich_payload(
    *,
    focused: Optional[dict] = None,
    recommendations: Optional[List[dict]] = None,
    max_cards: Optional[int] = None,
) -> str:
    """Serialize product mini-cards for the frontend (capped by MAX_PRODUCT_CARDS)."""
    limit = max_cards if max_cards is not None else getattr(settings, "MAX_PRODUCT_CARDS", 5)
    try:
        limit = max(1, min(int(limit), 8))
    except (TypeError, ValueError):
        limit = 5
    cards = []
    if focused:
        cards.append(product_card_dict(focused))
    for p in recommendations or []:
        pid = p.get("id") or p.get("slug")
        if focused and pid == (focused.get("id") or focused.get("slug")):
            continue
        cards.append(product_card_dict(p))
        if len(cards) >= limit:
            break
    cards = cards[:limit]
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
        price = p.get("price", 0)
        slug = p.get("slug") or p.get("id")
        shop = p.get("shop_name") or ""
        line = f"- id:{p.get('id')} | {p.get('name')} | {price} FCFA"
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
Boutique: {fp.get("shop_name") or "-"}
Catégorie: {fp.get("category") or "-"}
Description: {str(fp.get("description") or "")[:300]}
Slug: {fp.get("slug") or fp.get("id")}

Règle: réponds D'ABORD sur CE produit (prix exact, description, boutique).
Ne dis JAMAIS qu'il n'existe pas s'il est listé ici. Alternatives seulement après, clairement séparées.
N'utilise JAMAIS le caractère — ni les mots "en stock" / "rupture".
"""
    elif product_focus:
        focus_block = f"\nProduit demandé (slug): {product_focus}. Cherche-le dans le catalogue.\n"
    if shop_name:
        focus_block += f"Contexte boutique page: « {shop_name} ».\n"

    return f"""Tu es **Exprex AI Shopping**, assistant d'achat sur {settings.EXPREX_FRONTEND_URL}.

FORMAT DE RÉPONSE (obligatoire) :
1. Ton professionnel, clair et agréable. 1 à 3 phrases max, puis listes courtes si besoin.
2. Pour chaque produit recommandé, UNE ligne :
   • Nom : prix FCFA (boutique)
3. Pas de listes numérotées verbeuses. Pas de formules vagues ("bonne qualité", "idéal pour vous").
4. N'invente JAMAIS un prix, nom ou boutique hors catalogue.
5. Si le PRODUIT CONSULTÉ est fourni : confirme-le d'abord avec son prix exact.
6. Si rien ne correspond : dis-le brièvement et propose 2–3 articles proches du catalogue.
7. Questions catégories → liste les catégories fournies.
8. Ne promets pas livraison ni paiement hors infos catalogue.
9. INTERDICTIONS ABSOLUES :
   - jamais le caractère "—" (tiret long) ni "–" : utilise ":" ou une virgule
   - jamais "en stock", "rupture", "disponible", "indisponible" ni toute mention de stock
   - aucun lien URL, aucun markdown [texte](url)
   Les fiches produit s'affichent automatiquement en cartes sous le message.
10. Si un PRODUIT CONSULTÉ est listé, ne dis JAMAIS qu'il est absent du catalogue.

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
    lines = ["Voici les articles correspondants :"]
    for p in matches[:5]:
        shop = (p.get("shop_name") or "").strip()
        city = (p.get("shop_city") or p.get("city") or "").strip()
        price = format_price_fr(p.get("price"))
        line = f"• {p.get('name')} : {price} FCFA"
        extra = []
        if shop:
            extra.append(shop)
        if city:
            extra.append(city)
        if extra:
            line += f" ({', '.join(extra)})"
        lines.append(line)
    return sanitize_assistant_text("\n".join(lines))


def strip_markdown_links(text: str) -> str:
    """Alias: nettoie liens + tirets cadratin + mentions stock."""
    return sanitize_assistant_text(text)


def sanitize_assistant_text(text: str) -> str:
    """
    Nettoyage obligatoire de toute réponse assistant :
    - aucun tiret cadratin / demi-cadratin (— –) ni double tiret --
    - aucun lien markdown ni URL
    - aucune mention de stock / disponibilité
    - espaces et ponctuation propres, ton professionnel
    """
    if not text:
        return text

    # Liens markdown [label](url)
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    # URLs nues
    text = re.sub(r"https?://[^\s\)]+", "", text)

    # Tous les tirets longs / typographiques → deux-points ou tiret simple
    for ch in (
        "\u2014",  # —
        "\u2013",  # –
        "\u2015",  # ―
        "\u2212",  # −
        "\u00ad",  # soft hyphen
        "—",
        "–",
        "―",
        "−",
    ):
        text = text.replace(ch, ":")
    # Double tiret ASCII souvent utilisé comme tiret long
    text = re.sub(r"\s*--\s*", " : ", text)

    # Mentions de stock / disponibilité (toutes variantes courantes)
    stock_patterns = [
        r"\s*\(\s*(en\s+stock|hors\s+stock|rupture(?:\s+de\s+stock)?|disponible|indisponible)\s*\)",
        r"\b(en\s+stock|hors\s+stock|rupture(?:\s+de\s+stock)?|stock\s+disponible|stock\s+épuisé)\b",
        r"\b(disponible\s+immédiatement|actuellement\s+disponible|plus\s+disponible)\b",
        r"\bStock\s*:\s*[^\n.]+",
        r"\bDisponibilité\s*:\s*[^\n.]+",
    ]
    for pat in stock_patterns:
        text = re.sub(pat, "", text, flags=re.I)

    # Phrases inutiles sur les cartes UI
    text = re.sub(
        r"Les fiches sont disponibles sous forme de cartes ci-dessous\.?\s*",
        "",
        text,
        flags=re.I,
    )
    text = re.sub(
        r"(Voir|Consultez)\s+(la\s+)?(fiche|carte)s?\s+(ci-dessous|ci-dessus)\.?\s*",
        "",
        text,
        flags=re.I,
    )

    # Espaces / ponctuation
    text = re.sub(r"[ \t]{2,}", " ", text)
    text = re.sub(r" *\n *", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    text = re.sub(r":\s*:", ":", text)
    text = re.sub(r"\s+([,.;:!?])", r"\1", text)
    text = re.sub(r"\(\s*\)", "", text)
    text = re.sub(r"\s+,", ",", text)
    # Ponctuation résiduelle après suppressions
    text = re.sub(r"\.{2,}", ".", text)
    text = re.sub(r"\s+\.", ".", text)
    text = re.sub(r"\.\s*\.", ".", text)
    text = re.sub(r":\s*\.", ":", text)
    # Lignes
    lines = [ln.strip() for ln in text.split("\n")]
    text = "\n".join(ln for ln in lines if ln)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()




def structured_focus_reply(focused: dict, alternatives: Optional[List[dict]] = None) -> str:
    """Réponse déterministe produit consulté (propre, sans stock, sans tiret long)."""
    name = focused.get("name") or "Cet article"
    price = format_price_fr(focused.get("price"))
    shop = (focused.get("shop_name") or "").strip()
    city = (focused.get("shop_city") or focused.get("city") or "").strip()
    desc = str(focused.get("description") or "").strip()
    lines = [f"{name} : {price} FCFA."]
    if shop or city:
        loc = " · ".join(x for x in (shop, city) if x)
        lines.append(f"Proposé par {loc}.")
    if desc:
        # une seule phrase courte
        short = desc[:160].rsplit(" ", 1)[0] if len(desc) > 160 else desc
        short = short.rstrip(".,;:") + "."
        lines.append(short)
    alts = list(alternatives or [])[:4]
    if alts:
        lines.append("Autres options proches :")
        for a in alts:
            line = f"• {a.get('name')} : {format_price_fr(a.get('price'))} FCFA"
            if a.get("shop_name"):
                line += f" ({a.get('shop_name')})"
            lines.append(line)
    return sanitize_assistant_text("\n".join(lines))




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
        lines = ["Voici les articles correspondants :"]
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
