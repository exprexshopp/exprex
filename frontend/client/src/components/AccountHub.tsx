/**
 * Mon Compte - hub unifié pour tous les rôles (CUSTOMER / SELLER / ADMIN).
 * Affiche les infos personnelles, photo de profil, messagerie inbox,
 * notifications et accès rapide selon le rôle.
 */
import React, { useEffect, useState, useCallback } from 'react';
import {
  User,
  Mail,
  Phone,
  AtSign,
  MessageCircle,
  Bell,
  Camera,
  ChevronRight,
  Store,
  Heart,
  Settings,
  LogOut,
  Shield,
  Bot,
} from 'lucide-react';
import { useApp } from '../contexts/AppContext';
import { messagingApi, type Conversation } from '../services/messaging';
import { MessagingInbox } from './MessagingInbox';
import { openNativeChat } from './NativeChatModal';
import { logger } from '../lib/logger';

type Tab = 'overview' | 'messages' | 'notifications';

function initials(first?: string, last?: string, email?: string) {
  const a = (first || '').trim().charAt(0);
  const b = (last || '').trim().charAt(0);
  if (a || b) return `${a}${b}`.toUpperCase();
  return (email || '?').charAt(0).toUpperCase();
}

function roleLabel(role?: string) {
  switch (role) {
    case 'SELLER':
      return 'Vendeur';
    case 'ADMIN':
      return 'Administrateur';
    default:
      return 'Acheteur';
  }
}

function roleBadgeClass(role?: string) {
  switch (role) {
    case 'SELLER':
      return 'bg-emerald-100 text-emerald-700 dark:bg-emerald-900/40 dark:text-emerald-300';
    case 'ADMIN':
      return 'bg-amber-100 text-amber-800 dark:bg-amber-900/40 dark:text-amber-200';
    default:
      return 'bg-indigo-100 text-indigo-700 dark:bg-indigo-900/40 dark:text-indigo-300';
  }
}

export function AccountHub() {
  const { currentUser, handleNavigateHome, handleOpenAuthModal, handleNavigateSellerShop, handleNavigateCustomerArea } = useApp();
  const [tab, setTab] = useState<Tab>('overview');
  const [unreadTotal, setUnreadTotal] = useState(0);
  const [recentConversations, setRecentConversations] = useState<Conversation[]>([]);

  const loadMessagingPreview = useCallback(async () => {
    if (!currentUser) return;
    try {
      const isSeller = currentUser.role === 'SELLER' || currentUser.role === 'ADMIN';
      if (isSeller) {
        const [sellerRes, buyerRes] = await Promise.all([
          messagingApi.listConversations({ role: 'seller', filter: 'all' }),
          messagingApi.listConversations({ role: 'buyer', filter: 'all' }),
        ]);
        const sList = (sellerRes.conversations || []).map((c) => ({ ...c, _perspective: 'seller' as const }));
        const bList = (buyerRes.conversations || []).map((c) => ({ ...c, _perspective: 'buyer' as const }));
        const merged = [...sList, ...bList].sort((a, b) => {
          const ta = a.last_message_at || a.updated_at || '';
          const tb = b.last_message_at || b.updated_at || '';
          return tb.localeCompare(ta);
        });
        setRecentConversations(merged.slice(0, 5) as Conversation[]);
        const us = sList.reduce((acc, c) => acc + (c.unread_seller || 0), 0);
        const ub = bList.reduce((acc, c) => acc + (c.unread_buyer || 0), 0);
        setUnreadTotal(us + ub);
      } else {
        const res = await messagingApi.listConversations({ role: 'buyer', filter: 'all' });
        const list = res.conversations || [];
        setRecentConversations(list.slice(0, 5));
        setUnreadTotal(list.reduce((acc, c) => acc + (c.unread_buyer || 0), 0));
      }
    } catch (e) {
      logger.error('account messaging preview', e);
    }
  }, [currentUser]);

  useEffect(() => {
    loadMessagingPreview();
  }, [loadMessagingPreview]);

  if (!currentUser) {
    return (
      <div className="text-center py-16 space-y-4">
        <p className="text-slate-500">Connectez-vous pour accéder à votre compte.</p>
        <button
          type="button"
          onClick={() => handleOpenAuthModal('Connectez-vous à votre compte')}
          className="px-6 py-3 rounded-xl bg-indigo-600 text-white font-semibold"
        >
          Se connecter
        </button>
      </div>
    );
  }

  const fullName = [currentUser.first_name, currentUser.last_name].filter(Boolean).join(' ') || currentUser.username;
  const phone = (currentUser as any).phone || (currentUser as any).phone_number || null;
  const avatarUrl = (currentUser as any).avatar || (currentUser as any).photo || null;

  return (
    <div className="max-w-2xl mx-auto space-y-4 pb-8">
      {/* ===== Profile header ===== */}
      <div className="bg-gradient-to-br from-indigo-900 via-indigo-700 to-indigo-600 rounded-2xl p-6 text-white relative overflow-hidden">
        <div className="absolute -right-8 -top-8 w-40 h-40 rounded-full bg-white/5" />
        <div className="flex items-center gap-4 relative">
          <div className="relative shrink-0">
            {avatarUrl ? (
              <img
                src={avatarUrl}
                alt={fullName}
                className="w-20 h-20 rounded-2xl object-cover border-2 border-white/30"
              />
            ) : (
              <div className="w-20 h-20 rounded-2xl bg-white/20 flex items-center justify-center text-2xl font-bold border-2 border-white/30">
                {initials(currentUser.first_name, currentUser.last_name, currentUser.email)}
              </div>
            )}
            <button
              type="button"
              className="absolute -bottom-1 -right-1 w-8 h-8 rounded-full bg-white text-indigo-700 flex items-center justify-center shadow-md"
              title="Photo de profil (bientôt)"
              onClick={() => {}}
            >
              <Camera className="w-4 h-4" />
            </button>
          </div>
          <div className="min-w-0 flex-1">
            <h1 className="text-xl font-bold truncate">{fullName}</h1>
            <p className="text-indigo-200 text-sm truncate">{currentUser.email}</p>
            <span className={`inline-flex mt-2 text-xs font-semibold px-2.5 py-0.5 rounded-full ${roleBadgeClass(currentUser.role)} bg-white/90`}>
              {roleLabel(currentUser.role)}
            </span>
          </div>
        </div>
      </div>

      {/* ===== Tabs ===== */}
      <div className="flex gap-1 p-1 bg-slate-100 dark:bg-slate-800 rounded-xl">
        {(
          [
            { id: 'overview' as Tab, label: 'Profil', icon: User },
            { id: 'messages' as Tab, label: 'Messagerie', icon: MessageCircle, badge: unreadTotal },
            { id: 'notifications' as Tab, label: 'Notifs', icon: Bell },
          ] as const
        ).map(({ id, label, icon: Icon, badge }) => (
          <button
            key={id}
            type="button"
            onClick={() => setTab(id)}
            className={`flex-1 flex items-center justify-center gap-1.5 py-2.5 rounded-lg text-sm font-medium transition-all ${
              tab === id
                ? 'bg-white dark:bg-slate-900 text-indigo-600 dark:text-indigo-400 shadow-sm'
                : 'text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-slate-200'
            }`}
          >
            <Icon className="w-4 h-4" />
            <span className="hidden sm:inline">{label}</span>
            {badge != null && badge > 0 && (
              <span className="min-w-[18px] h-[18px] px-1 rounded-full bg-red-500 text-white text-[10px] font-bold flex items-center justify-center">
                {badge > 99 ? '99+' : badge}
              </span>
            )}
          </button>
        ))}
      </div>

      {/* ===== Tab content ===== */}
      {tab === 'overview' && (
        <div className="space-y-4">
          {/* Infos personnelles */}
          <section className="bg-white dark:bg-slate-800 rounded-2xl border border-slate-100 dark:border-slate-700 shadow-sm overflow-hidden">
            <div className="px-5 py-3 border-b border-slate-100 dark:border-slate-700 flex items-center gap-2">
              <User className="w-4 h-4 text-indigo-500" />
              <h2 className="font-semibold text-slate-900 dark:text-white text-sm">Informations personnelles</h2>
            </div>
            <ul className="divide-y divide-slate-100 dark:divide-slate-700">
              <InfoRow icon={User} label="Nom complet" value={fullName} />
              <InfoRow icon={AtSign} label="Nom d'utilisateur" value={currentUser.username} />
              <InfoRow icon={Mail} label="Email" value={currentUser.email} />
              <InfoRow
                icon={Phone}
                label="Téléphone"
                value={phone || 'Non renseigné'}
                muted={!phone}
              />
              {currentUser.gender && (
                <InfoRow icon={User} label="Genre" value={currentUser.gender} />
              )}
            </ul>
          </section>

          {/* Accès rapides */}
          <section className="bg-white dark:bg-slate-800 rounded-2xl border border-slate-100 dark:border-slate-700 shadow-sm overflow-hidden">
            <div className="px-5 py-3 border-b border-slate-100 dark:border-slate-700">
              <h2 className="font-semibold text-slate-900 dark:text-white text-sm">Accès rapides</h2>
            </div>
            <div className="p-2">
              <QuickLink
                icon={MessageCircle}
                label="Messagerie"
                description={
                  unreadTotal > 0
                    ? `${unreadTotal} message${unreadTotal > 1 ? 's' : ''} non lu${unreadTotal > 1 ? 's' : ''}`
                    : 'Voir toutes vos conversations'
                }
                badge={unreadTotal}
                onClick={() => setTab('messages')}
              />
              <QuickLink
                icon={Bell}
                label="Notifications"
                description="Alertes et mises à jour"
                onClick={() => setTab('notifications')}
              />
              {currentUser.role === 'SELLER' && (
                <QuickLink
                  icon={Store}
                  label="Ma boutique"
                  description="Gérer produits, horaires, vitrine"
                  onClick={() => handleNavigateSellerShop()}
                />
              )}
              {currentUser.role === 'CUSTOMER' && (
                <QuickLink
                  icon={Heart}
                  label="Mes favoris"
                  description="Produits enregistrés"
                  onClick={() => handleNavigateCustomerArea()}
                />
              )}
              <QuickLink
                icon={Settings}
                label="Paramètres du compte"
                description="Mot de passe, préférences"
                onClick={() => {}}
              />
            </div>
          </section>

          {/* Aperçu conversations récentes */}
          {recentConversations.length > 0 && (
            <section className="bg-white dark:bg-slate-800 rounded-2xl border border-slate-100 dark:border-slate-700 shadow-sm overflow-hidden">
              <div className="px-5 py-3 border-b border-slate-100 dark:border-slate-700 flex items-center justify-between">
                <h2 className="font-semibold text-slate-900 dark:text-white text-sm">Conversations récentes</h2>
                <button
                  type="button"
                  onClick={() => setTab('messages')}
                  className="text-xs text-indigo-600 dark:text-indigo-400 font-medium"
                >
                  Tout voir
                </button>
              </div>
              <ul className="divide-y divide-slate-100 dark:divide-slate-700">
                {recentConversations.map((c) => {
                  const perspective = (c as any)._perspective
                    || (currentUser.role === 'SELLER' || currentUser.role === 'ADMIN' ? 'seller' : 'buyer');
                  const asSeller = perspective === 'seller';
                  const unread = asSeller ? c.unread_seller : c.unread_buyer;
                  const title = asSeller
                    ? `Vendeur · ${c.product_name || c.shop_name || 'Client'}`
                    : `Acheteur · ${c.shop_name || c.shop_slug || 'Boutique'}`;
                  return (
                    <li key={c.id}>
                      <button
                        type="button"
                        className="w-full flex items-center gap-3 px-4 py-3 hover:bg-slate-50 dark:hover:bg-slate-700/50 text-left"
                        onClick={() => {
                          // Ouvre le fil EXISTANT (destinataire inclus) via conversation_id
                          openNativeChat({
                            conversation_id: c.id,
                            shop_id: c.shop_id,
                            seller_id: c.seller_id,
                            shop_slug: c.shop_slug,
                            shop_name: c.shop_name,
                            product_id: c.product_id,
                            product_slug: c.product_slug,
                            product_name: c.product_name,
                            product_price: c.product_price,
                            product_image: c.product_image,
                          });
                        }}
                      >
                        <div className="w-10 h-10 rounded-xl bg-indigo-100 dark:bg-indigo-900/40 flex items-center justify-center shrink-0">
                          {c.last_message_by === 'ai' ? (
                            <Bot className="w-5 h-5 text-violet-600" />
                          ) : (
                            <MessageCircle className="w-5 h-5 text-indigo-600" />
                          )}
                        </div>
                        <div className="flex-1 min-w-0">
                          <p className="text-sm font-medium text-slate-900 dark:text-white truncate">{title}</p>
                          <p className="text-xs text-slate-500 truncate">
                            {c.last_message_preview || 'Aucun message'}
                          </p>
                        </div>
                        {unread > 0 && (
                          <span className="min-w-[20px] h-5 px-1.5 rounded-full bg-red-500 text-white text-[10px] font-bold flex items-center justify-center">
                            {unread}
                          </span>
                        )}
                        <ChevronRight className="w-4 h-4 text-slate-400 shrink-0" />
                      </button>
                    </li>
                  );
                })}
              </ul>
            </section>
          )}

          {/* Zone rôle (vendeur / acheteur) - conservée pour ne pas régresser */}
          <div id="role-section" className="pt-2">
            <p className="text-xs font-medium text-slate-400 uppercase tracking-wider px-1 mb-2">
              {currentUser.role === 'SELLER' ? 'Espace vendeur' : currentUser.role === 'ADMIN' ? 'Administration' : 'Espace acheteur'}
            </p>
            {/* Les dashboards existants restent montés par App.tsx sous AccountHub si besoin */}
          </div>
        </div>
      )}

      {tab === 'messages' && (
        <MessagingInbox
          accountRole={currentUser.role}
          onOpenConversation={(conv) => {
            openNativeChat({
              conversation_id: conv.id,
              shop_id: conv.shop_id,
              seller_id: conv.seller_id,
              shop_slug: conv.shop_slug,
              shop_name: conv.shop_name,
              product_id: conv.product_id,
              product_slug: conv.product_slug,
              product_name: conv.product_name,
              product_price: conv.product_price,
              product_image: conv.product_image,
            });
          }}
          onUnreadChange={({ seller, buyer }) => setUnreadTotal(seller + buyer)}
        />
      )}

      {tab === 'notifications' && (
        <div className="bg-white dark:bg-slate-800 rounded-2xl border border-slate-100 dark:border-slate-700 shadow-sm p-8 text-center">
          <Bell className="w-10 h-10 text-slate-300 mx-auto mb-3" />
          <p className="text-slate-500 text-sm">Aucune notification pour le moment.</p>
          <p className="text-slate-400 text-xs mt-1">
            Les nouveaux messages et alertes boutique apparaîtront ici.
          </p>
        </div>
      )}
    </div>
  );
}

function InfoRow({
  icon: Icon,
  label,
  value,
  muted,
}: {
  icon: React.ElementType;
  label: string;
  value: string;
  muted?: boolean;
}) {
  return (
    <li className="flex items-center gap-3 px-5 py-3.5">
      <div className="w-9 h-9 rounded-xl bg-slate-100 dark:bg-slate-700 flex items-center justify-center shrink-0">
        <Icon className="w-4 h-4 text-slate-500 dark:text-slate-400" />
      </div>
      <div className="min-w-0 flex-1">
        <p className="text-[11px] text-slate-400 uppercase tracking-wide">{label}</p>
        <p className={`text-sm font-medium truncate ${muted ? 'text-slate-400 italic' : 'text-slate-900 dark:text-white'}`}>
          {value}
        </p>
      </div>
    </li>
  );
}

function QuickLink({
  icon: Icon,
  label,
  description,
  badge,
  onClick,
}: {
  icon: React.ElementType;
  label: string;
  description: string;
  badge?: number;
  onClick: () => void;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      className="w-full flex items-center gap-3 px-3 py-3 rounded-xl hover:bg-slate-50 dark:hover:bg-slate-700/50 text-left transition-colors"
    >
      <div className="w-10 h-10 rounded-xl bg-indigo-50 dark:bg-indigo-950/50 flex items-center justify-center shrink-0">
        <Icon className="w-5 h-5 text-indigo-600 dark:text-indigo-400" />
      </div>
      <div className="flex-1 min-w-0">
        <p className="text-sm font-semibold text-slate-900 dark:text-white">{label}</p>
        <p className="text-xs text-slate-500 truncate">{description}</p>
      </div>
      {badge != null && badge > 0 && (
        <span className="min-w-[20px] h-5 px-1.5 rounded-full bg-red-500 text-white text-[10px] font-bold flex items-center justify-center">
          {badge}
        </span>
      )}
      <ChevronRight className="w-4 h-4 text-slate-400 shrink-0" />
    </button>
  );
}
