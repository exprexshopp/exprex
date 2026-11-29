# Exprex — Messagerie + Mon Compte (feature/messaging)

## Nouveautés interface Mon Compte

### AccountHub (`components/AccountHub.tsx`)
Hub unifié pour **tous les utilisateurs** (acheteur, vendeur, admin) :

- En-tête profil : avatar (initiales ou photo), nom, email, badge rôle
- Infos personnelles : nom, username, email, téléphone (si dispo), genre
- Onglets : **Profil** | **Messagerie** | **Notifications**
- Badge non-lus sur l’onglet Messagerie
- Accès rapides + conversations récentes
- Zone rôle (espace vendeur / acheteur) en bas

### MessagingInbox (`components/MessagingInbox.tsx`)
Inbox globale avec filtres PDF :
Toutes · Non lues · En attente · IA · Humain · Archivées

---

## Branchement dans App.tsx

Remplacer le bloc dashboard actuel :

```tsx
// Avant
{viewMode === 'dashboard' && currentUser && (
  currentUser.role === 'SELLER'
    ? <SellerDashboard />
    : <CustomerDashboard />
)}

// Après
import { AccountHub } from './components/AccountHub';
import { NativeChatModal } from './components/NativeChatModal';

{viewMode === 'dashboard' && currentUser && (
  <>
    <AccountHub />
    {/* Optionnel : conserver les dashboards détaillés en dessous */}
    {currentUser.role === 'SELLER' ? <SellerDashboard /> : <CustomerDashboard />}
  </>
)}

// Dans les modals (près de ChatAssistModal) :
<NativeChatModal />
```

## Variables Vercel (chatbot)
- JWT_SECRET = SECRET_KEY du backend
- LLM_MOCK=false
- DATABASE_URL (Neon)
- OPENAI_API_KEY

Le bouton produit **Chat** (indigo) ouvre la conversation native.
L’assistant global reste inchangé.
