# Rapport de correctif — Exprex AI intention + focus produit

**Dépôt source :** https://github.com/exprexshopp/exprex (branche main, commit 37e0d4e…)  
**Date :** 2026-12-16

## Cause racine confirmée (chat.py)

```python
if candidate and (
    intent in ("product_focus", "product_search")  # ← product_search gardait la robe
    or interest_about_page
    or (candidate.get("name") or "").lower() in msg_l
):
    focused_product = candidate
```

Toute recherche (`product_search`) réutilisait le `product_slug` de session → template « Robe: 6500 FCFA ».

Second facteur : `_heuristic_intent` dans `llm.py` classait **par défaut** presque tout en `product_search`.

## Fichiers livrés

| Fichier | Action |
|---------|--------|
| `chatbot/app/services/conversation_intent.py` | **Créé** — intentions, état, `should_keep_session_focus` |
| `chatbot/app/routers/chat.py` | **Modifié** — intention unifiée avant focus ; libère `product_slug` ; catalogue conditionnel ; `meta_json` état |
| `chatbot/app/services/llm.py` | **Modifié** — heuristique : meta/faq/other, product_search seulement si signal produit |
| `chatbot/app/services/messaging_reply.py` | **Modifié** — même moteur, `active_product`, pas de catalogue pour meta/faq |
| `chatbot/tests/test_conversation_intent.py` | **Créé** — régression robe + meta + topic |

## Phases couvertes

- P1 audit (dépôt GitHub)
- P2–P3 moteur intention + état (`ConversationState` / `meta_json`)
- P4 chat web (focus)
- P5 messagerie
- P6 cartes / catalogue conditionnels
- P9 tests unitaires intention (7 passed)

## Déploiement

1. Copier les fichiers sous `chatbot/app/...` du dépôt `exprexshopp/exprex`.
2. Redéployer le service chatbot Vercel.
3. Pas de migration SQL obligatoire (`meta_json` existe déjà sur `ChatSession`).
4. Vérifier manuellement : ouvrir une fiche robe → demander un PC → plus de template robe.

## Non inclus (P2 plan)

PWA / push (hors priorité fiabilité conversationnelle).

## Non déclaré opérationnel en prod

Les tests d’intégration HTTP sur Vercel n’ont pas été exécutés depuis cet environnement.
