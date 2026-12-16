# Exprex — correctifs messagerie et chatbot (incrémental)

Ne remplace pas l'architecture. À fusionner dans le service chatbot déjà en 1.4.0
(`messaging-product-context`) et le front existant.

## Contenu

| Fichier | Rôle |
|---|---|
| `chatbot/app/services/conversation_context.py` | Critères, changement de sujet, ordinal, refus, cartes conditionnelles, historique sans doublon ni message système |
| `chatbot/app/services/messaging_reply.py` | `prepare_ai_turn()` à appeler dans `send_message` à la place du prompt court |
| `frontend/SellerBotPanel.tsx` | Panneau réel (remplace le stub `return null`) |
| `backend/messaging_stats.py` | Stats vendeur calculées sur les lignes |
| `backend/email_digest.py` | Mail groupé (fenêtre 15 min) + texte de récap quotidien |
| `pwa/manifest.webmanifest`, `pwa/sw.js` | Manifeste + SW push |
| `chatbot/tests/test_context_scenarios.py` | Scénarios A–G |
| `chatbot/tests/test_email_grouping.py` | Regroupement e-mail |

## Intégration `send_message` (remplace le bloc IA)

```python
from app.services.messaging_reply import prepare_ai_turn
from app.services.context import load_catalog_products

catalog = load_catalog_products(db, shop_id=conv.shop_id)
system, hist, cards_json, focused = prepare_ai_turn(
    shop_name=conv.shop_name,
    custom_instructions=config.custom_instructions,
    context_json=config.context_json,
    history_messages=[{
        "sender_role": m.sender_role,
        "content": m.content,
        "rich_json": m.rich_json,
    } for m in history],
    user_text=payload.content,
    catalog=catalog,
)
reply_text = await generate_reply(
    system_prompt=system,
    user_message=payload.content,
    history=hist,
)
# si cards_json: l'enregistrer dans MessagingMessage.rich_json de la réponse IA
```

Le mode `human` existant ne doit pas appeler ce bloc (`if conv.mode == "auto" and is_buyer`).

## Sécurité

- Lecture / envoi : `user.id` doit être `buyer_id` ou `seller_id`.
- Changement de mode : vendeur uniquement.
- PUT config : `seller_id` du record doit être l'utilisateur.

## Non inclus volontairement

- Pas de WebSocket.
- Pas de seconde base de configuration.
- Pas de suppression de l'inbox ni des conversations existantes.
- Push uniquement si permission + abonnement ; sinon repli e-mail groupé.
