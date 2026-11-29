# Exprex Messaging — Patch (feature/messaging)

## Contenu

```
chatbot/
  app/
    models/conversation.py          ← NOUVEAU
    models/__init__.py              ← modifié
    schemas/messaging.py            ← NOUVEAU
    routers/messaging.py            ← NOUVEAU
    deps.py                         ← NOUVEAU
    config.py                       ← modifié (JWT_SECRET, LLM_MOCK)
    database.py                     ← modifié (init tables)
    main.py                         ← modifié (router messaging)
  requirements.txt                  ← +PyJWT

frontend/client/src/
  services/messaging.ts             ← NOUVEAU
  components/NativeChatModal.tsx    ← NOUVEAU
  components/ProductDetail.tsx      ← modifié (bouton "Chat")

backend/app/routers/
  chatbot_bridge_messaging_addition.py  ← à fusionner dans chatbot_bridge.py
```

## Installation (branche feature/messaging)

1. Checkout `feature/messaging`
2. Copier les fichiers chatbot → dossier `chatbot/`
3. Copier `messaging.ts` et `NativeChatModal.tsx` → `frontend/client/src/...`
4. Remplacer `ProductDetail.tsx` (ou appliquer le diff bouton)
5. Dans `App.tsx` ajouter :
   ```tsx
   import { NativeChatModal } from './components/NativeChatModal';
   // ...
   <NativeChatModal />
   ```
6. Fusionner le contenu de `chatbot_bridge_messaging_addition.py` dans `backend/app/routers/chatbot_bridge.py`
7. Variables Vercel (chatbot) :
   - JWT_SECRET = même valeur que SECRET_KEY du backend
   - LLM_MOCK=false
   - DATABASE_URL (Neon)
   - OPENAI_API_KEY

Le bouton indigo produit s'appelle maintenant **Chat** et ouvre la messagerie native.
L'assistant global (ExprexChatWidget) reste inchangé.
