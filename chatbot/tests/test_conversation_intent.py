"""Tests Phase 2–6 : intention, focus session, cartes."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.conversation_intent import (
    INTENT_ABOUT_ACTIVE,
    INTENT_FAQ,
    INTENT_META,
    INTENT_NEW_SEARCH,
    INTENT_TOPIC_SWITCH,
    resolve_intent,
    should_call_catalog,
    should_keep_session_focus,
    should_show_cards,
)

ROBE = {"id": "1", "slug": "robe-79a1", "name": "Robe", "price": 6500, "shop_id": "s1"}


def test_new_search_releases_robe_focus():
    intent = resolve_intent(
        "je veux un pc pour le gaming",
        llm_intent="product_search",
        session_product=ROBE,
    )
    assert intent in (INTENT_NEW_SEARCH, INTENT_TOPIC_SWITCH)
    assert should_keep_session_focus(intent, session_product=ROBE, user_text="je veux un pc pour le gaming") is False


def test_computer_english_releases_focus():
    intent = resolve_intent("COMPUTER", llm_intent="product_search", session_product=ROBE)
    assert intent in (INTENT_NEW_SEARCH, INTENT_TOPIC_SWITCH)
    assert should_keep_session_focus(intent, session_product=ROBE, user_text="COMPUTER") is False


def test_about_active_keeps_focus():
    intent = resolve_intent(
        "quelle est sa RAM ?",
        llm_intent="product_focus",
        session_product={"id": "2", "name": "HP Zbook G6", "slug": "hp"},
    )
    assert intent == INTENT_ABOUT_ACTIVE
    assert should_keep_session_focus(
        intent,
        session_product={"id": "2", "name": "HP Zbook G6", "slug": "hp"},
        user_text="quelle est sa RAM ?",
    )


def test_meta_no_catalog():
    intent = resolve_intent(
        "quel modele llm utilise tu",
        llm_intent="product_search",
        session_product=ROBE,
    )
    assert intent == INTENT_META
    assert should_call_catalog(intent) is False
    assert should_show_cards(intent, has_matches=True) is False


def test_faq_livraison():
    intent = resolve_intent(
        "proposez vous la livraison ?",
        llm_intent="help",
        session_product=ROBE,
    )
    assert intent == INTENT_FAQ
    assert should_call_catalog(intent) is False


def test_topic_switch():
    intent = resolve_intent(
        "Finalement, je préfère un ordinateur",
        llm_intent="product_search",
        session_product=ROBE,
    )
    assert intent in (INTENT_TOPIC_SWITCH, INTENT_NEW_SEARCH)
    assert should_keep_session_focus(intent, session_product=ROBE, user_text="Finalement, je préfère un ordinateur") is False


def test_llm_product_search_must_not_keep_session_robe():
    """Régression exacte du bug production."""
    assert (
        should_keep_session_focus(
            "product_search",
            session_product=ROBE,
            user_text="un ordinateur",
        )
        is False
    )
