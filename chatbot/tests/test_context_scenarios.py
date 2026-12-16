"""Scénarios A–G du cahier Exprex (logique pure, sans DB)."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.conversation_context import (
    build_llm_history,
    derive_criteria,
    filter_catalog,
    resolve_ordinal,
    should_show_cards,
)

CATALOG = [
    {"id": "1", "name": "HP Pavilion 14", "brand": "HP", "category": "ordinateur portable", "price": 145000, "in_stock": True},
    {"id": "2", "name": "Dell Inspiron", "brand": "Dell", "category": "ordinateur portable", "price": 180000, "in_stock": True},
    {"id": "3", "name": "Samsung A15", "brand": "Samsung", "category": "téléphone", "price": 90000, "in_stock": True},
    {"id": "4", "name": "Tecno Camon", "brand": "Tecno", "category": "téléphone", "price": 75000, "in_stock": False},
]


def test_a_progressive_search():
    msgs = [
        {"sender_role": "buyer", "content": "Je cherche un ordinateur portable."},
        {"sender_role": "ai", "content": "Quel est votre budget ?"},
        {"sender_role": "buyer", "content": "150 000 FCFA maximum."},
        {"sender_role": "ai", "content": "Vous avez une préférence de marque ?"},
        {"sender_role": "buyer", "content": "HP."},
    ]
    c = derive_criteria(msgs)
    assert c["product_type"] == "ordinateur portable"
    assert c["budget_max"] == 150000
    assert c["brand"] == "HP"
    found = filter_catalog(CATALOG, c)
    assert [p["name"] for p in found] == ["HP Pavilion 14"]
    assert should_show_cards(msgs[0]["content"]) is True


def test_b_ordinal():
    cards = {
        "type": "product_cards",
        "products": [
            {"name": "A"},
            {"name": "B"},
            {"name": "HP Pavilion 14", "price": 145000, "in_stock": True},
        ],
    }
    msgs = [{"sender_role": "ai", "content": "Voici 3 produits", "rich_json": json.dumps(cards)}]
    p = resolve_ordinal("Le troisième produit est-il disponible ?", msgs)
    assert p and p["name"] == "HP Pavilion 14"
    assert resolve_ordinal("Le dixième produit ?", msgs) is None
    assert should_show_cards("Le troisième produit est-il disponible ?", has_ordinal=True) is False


def test_c_general_no_cards():
    assert should_show_cards("À quoi sert un onduleur ?") is False
    assert should_show_cards("Bonjour") is False
    assert should_show_cards("Quelle est la différence entre SSD et HDD ?") is False
    assert should_show_cards("Merci pour les informations.") is False


def test_d_topic_switch():
    msgs = [
        {"sender_role": "buyer", "content": "Je cherche un téléphone Samsung."},
        {"sender_role": "buyer", "content": "Finalement, je préfère un ordinateur."},
    ]
    c = derive_criteria(msgs)
    assert c["product_type"] == "ordinateur"
    assert c["brand"] is None


def test_e_refusal():
    cards = {"type": "product_cards", "products": [{"name": "HP Pavilion 14", "price": 145000}]}
    msgs = [
        {"sender_role": "ai", "content": "Je propose ceci", "rich_json": json.dumps(cards)},
        {"sender_role": "buyer", "content": "Non, pas celui-là, trop cher."},
    ]
    c = derive_criteria(msgs)
    assert "HP Pavilion 14" in c["rejected"]
    assert (
        filter_catalog(
            CATALOG,
            {**c, "product_type": "ordinateur portable", "brand": "HP", "budget_max": 200000},
        )
        == []
    )


def test_f_city_kept():
    msgs = [
        {"sender_role": "buyer", "content": "Quelles sont les infos de livraison ?"},
        {"sender_role": "buyer", "content": "C'est pour à Dakar."},
    ]
    c = derive_criteria(msgs)
    assert c["city"] == "Dakar"


def test_g_history_includes_seller_not_system_no_dup():
    msgs = [
        {"sender_role": "buyer", "content": "Bonjour"},
        {"sender_role": "ai", "content": "Bonjour, je peux aider."},
        {"sender_role": "system", "content": "Mode humain activé"},
        {"sender_role": "seller", "content": "Je prends le relais, livraison 48h."},
        {"sender_role": "buyer", "content": "Et le prix ?"},
    ]
    hist = build_llm_history(msgs, "Et le prix ?")
    roles_contents = [(h["role"], h["content"]) for h in hist]
    assert ("user", "Et le prix ?") not in roles_contents
    assert any(c.startswith("[Vendeur]") for _, c in roles_contents)
    assert all("Mode humain" not in c for _, c in roles_contents)


def test_cards_only_on_search():
    assert should_show_cards("Propose-moi des téléphones Samsung.") is True
    assert should_show_cards("Quel est le prix du deuxième produit ?") is False
