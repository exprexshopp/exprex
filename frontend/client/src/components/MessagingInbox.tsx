/**
 * Inbox messagerie — conversations séparées vendeur / acheteur.
 * - En tant que vendeur : clients qui contactent ta boutique
 * - En tant qu'acheteur : fils que tu as ouverts chez d'autres boutiques
 */
import React, { useEffect, useState, useCallback } from 'react';
import { MessageCircle, Bot, Archive, Loader2, Search, Store, ShoppingBag } from 'lucide-react';
import { messagingApi, type Conversation } from '../services/messaging';
import { logger } from '../lib/logger';

type Filter = 'all' | 'unread' | 'pending' | 'ia' | 'human' | 'archived';
type Perspective = 'seller' | 'buyer';

const FILTERS: { id: Filter; label: string }[] = [
  { id: 'all', label: 'Toutes' },
  { id: 'unread', label: 'Non lues' },
  { id: 'pending', label: 'En attente' },
  { id: 'ia', label: 'IA' },
  { id: 'human', label: 'Humain' },
  { id: 'archived', label: 'Archivées' },
];

type Props = {
  /** Rôle compte Exprex (SELLER peut voir les deux perspectives) */
  accountRole?: string | null;
  /** Perspective forcée (optionnel). Sinon : seller si SELLER, sinon buyer */
  initialPerspective?: Perspective;
  onOpenConversation: (conv: Conversation, perspective: Perspective) => void;
  /** Notifie le parent des non-lus par perspective (optionnel) */
  onUnreadChange?: (totals: { seller: number; buyer: number }) => void;
};

export function MessagingInbox({
  accountRole,
  initialPerspective,
  onOpenConversation,
  onUnreadChange,
}: Props) {
  const canSell = accountRole === 'SELLER' || accountRole === 'ADMIN';
  const [perspective, setPerspective] = useState<Perspective>(
    () => initialPerspective || (canSell ? 'seller' : 'buyer')
  );
  const [filter, setFilter] = useState<Filter>('all');
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState('');
  const [unreadSeller, setUnreadSeller] = useState(0);
  const [unreadBuyer, setUnreadBuyer] = useState(0);

  const loadUnreadBadges = useCallback(async () => {
    if (!canSell) {
      try {
        const res = await messagingApi.listConversations({ role: 'buyer', filter: 'all' });
        const list = res.conversations || [];
        const u = list.reduce((a, c) => a + (c.unread_buyer || 0), 0);
        setUnreadBuyer(u);
        setUnreadSeller(0);
        onUnreadChange?.({ seller: 0, buyer: u });
      } catch {
        /* ignore */
      }
      return;
    }
    try {
      const [sellerRes, buyerRes] = await Promise.all([
        messagingApi.listConversations({ role: 'seller', filter: 'all' }),
        messagingApi.listConversations({ role: 'buyer', filter: 'all' }),
      ]);
      const sList = sellerRes.conversations || [];
      const bList = buyerRes.conversations || [];
      const us = sList.reduce((a, c) => a + (c.unread_seller || 0), 0);
      const ub = bList.reduce((a, c) => a + (c.unread_buyer || 0), 0);
      setUnreadSeller(us);
      setUnreadBuyer(ub);
      onUnreadChange?.({ seller: us, buyer: ub });
    } catch (e) {
      logger.error('inbox unread badges', e);
    }
  }, [canSell, onUnreadChange]);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const res = await messagingApi.listConversations({
        role: perspective,
        filter: filter === 'all' ? undefined : filter,
      });
      setConversations(res.conversations || []);
    } catch (e) {
      logger.error('inbox load', e);
      setConversations([]);
    } finally {
      setLoading(false);
    }
  }, [perspective, filter]);

  useEffect(() => {
    load();
  }, [load]);

  useEffect(() => {
    loadUnreadBadges();
  }, [loadUnreadBadges, conversations]);

  const filtered = conversations.filter((c) => {
    if (!search.trim()) return true;
    const q = search.toLowerCase();
    return (
      (c.shop_name || '').toLowerCase().includes(q) ||
      (c.product_name || '').toLowerCase().includes(q) ||
      (c.last_message_preview || '').toLowerCase().includes(q)
    );
  });

  return (
    <div className="bg-white dark:bg-slate-800 rounded-2xl border border-slate-100 dark:border-slate-700 shadow-sm overflow-hidden">
      {/* Perspective : Vendeur / Acheteur */}
      {canSell ? (
        <div className="grid grid-cols-2 gap-1 p-2 border-b border-slate-100 dark:border-slate-700 bg-slate-50 dark:bg-slate-900/50">
          <button
            type="button"
            onClick={() => setPerspective('seller')}
            className={`flex items-center justify-center gap-1.5 py-2.5 rounded-xl text-sm font-semibold transition-all ${
              perspective === 'seller'
                ? 'bg-emerald-600 text-white shadow-sm'
                : 'text-slate-600 dark:text-slate-300 hover:bg-white dark:hover:bg-slate-800'
            }`}
          >
            <Store className="w-4 h-4" />
            <span className="truncate">Ma boutique</span>
            {unreadSeller > 0 && (
              <span
                className={`min-w-[18px] h-[18px] px-1 rounded-full text-[10px] font-bold flex items-center justify-center ${
                  perspective === 'seller' ? 'bg-white text-emerald-700' : 'bg-red-500 text-white'
                }`}
              >
                {unreadSeller > 99 ? '99+' : unreadSeller}
              </span>
            )}
          </button>
          <button
            type="button"
            onClick={() => setPerspective('buyer')}
            className={`flex items-center justify-center gap-1.5 py-2.5 rounded-xl text-sm font-semibold transition-all ${
              perspective === 'buyer'
                ? 'bg-indigo-600 text-white shadow-sm'
                : 'text-slate-600 dark:text-slate-300 hover:bg-white dark:hover:bg-slate-800'
            }`}
          >
            <ShoppingBag className="w-4 h-4" />
            <span className="truncate">Mes contacts</span>
            {unreadBuyer > 0 && (
              <span
                className={`min-w-[18px] h-[18px] px-1 rounded-full text-[10px] font-bold flex items-center justify-center ${
                  perspective === 'buyer' ? 'bg-white text-indigo-700' : 'bg-red-500 text-white'
                }`}
              >
                {unreadBuyer > 99 ? '99+' : unreadBuyer}
              </span>
            )}
          </button>
        </div>
      ) : null}

      <div className="px-3 pt-2 pb-1">
        <p className="text-[11px] text-slate-500 dark:text-slate-400">
          {perspective === 'seller'
            ? 'Conversations en tant que vendeur — clients qui contactent votre boutique.'
            : 'Conversations en tant qu’acheteur — boutiques que vous avez contactées.'}
        </p>
      </div>

      {/* Search */}
      <div className="p-3 border-b border-slate-100 dark:border-slate-700">
        <div className="relative">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-slate-400" />
          <input
            type="search"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder={
              perspective === 'seller'
                ? 'Rechercher un client ou un produit…'
                : 'Rechercher une boutique…'
            }
            className="w-full pl-9 pr-3 py-2 rounded-xl border border-slate-200 dark:border-slate-600 bg-slate-50 dark:bg-slate-900 text-sm outline-none focus:ring-2 focus:ring-indigo-500"
          />
        </div>
      </div>

      {/* Filters */}
      <div className="flex gap-1.5 px-3 py-2 overflow-x-auto border-b border-slate-100 dark:border-slate-700 scrollbar-hide">
        {FILTERS.map((f) => (
          <button
            key={f.id}
            type="button"
            onClick={() => setFilter(f.id)}
            className={`shrink-0 px-3 py-1.5 rounded-full text-xs font-medium transition-colors ${
              filter === f.id
                ? 'bg-indigo-600 text-white'
                : 'bg-slate-100 dark:bg-slate-700 text-slate-600 dark:text-slate-300 hover:bg-slate-200 dark:hover:bg-slate-600'
            }`}
          >
            {f.label}
          </button>
        ))}
      </div>

      {/* List */}
      <div className="min-h-[240px] max-h-[50vh] overflow-y-auto">
        {loading && (
          <div className="flex justify-center py-12">
            <Loader2 className="w-6 h-6 animate-spin text-indigo-500" />
          </div>
        )}
        {!loading && filtered.length === 0 && (
          <div className="text-center py-12 px-4">
            <MessageCircle className="w-10 h-10 text-slate-300 mx-auto mb-2" />
            <p className="text-sm text-slate-500">Aucune conversation</p>
            <p className="text-xs text-slate-400 mt-1">
              {perspective === 'buyer'
                ? 'Contactez un vendeur depuis une fiche produit (bouton Chat).'
                : 'Les messages de vos clients apparaîtront ici.'}
            </p>
          </div>
        )}
        {!loading &&
          filtered.map((c) => {
            const unread = perspective === 'seller' ? c.unread_seller : c.unread_buyer;
            const title =
              perspective === 'seller'
                ? c.product_name || 'Conversation client'
                : c.shop_name || c.shop_slug || 'Boutique';
            const badgeLabel = perspective === 'seller' ? 'Vendeur' : 'Acheteur';
            const badgeClass =
              perspective === 'seller'
                ? 'bg-emerald-100 text-emerald-700 dark:bg-emerald-900/40 dark:text-emerald-300'
                : 'bg-indigo-100 text-indigo-700 dark:bg-indigo-900/40 dark:text-indigo-300';
            const productLine =
              c.product_name
                ? `${c.product_name}${c.product_price != null ? ` · ${c.product_price} FCFA` : ''}`
                : null;
            const subtitle = c.last_message_preview || 'Aucun message';
            const isArchived = c.status === 'archived';
            const isAi = c.mode === 'auto' || c.last_message_by === 'ai';

            return (
              <button
                key={`${perspective}-${c.id}`}
                type="button"
                onClick={() => onOpenConversation(c, perspective)}
                className="w-full flex items-start gap-3 px-4 py-3 text-left hover:bg-slate-50 dark:hover:bg-slate-700/40 border-b border-slate-50 dark:border-slate-700/50 last:border-0"
              >
                <div
                  className={`w-10 h-10 rounded-xl flex items-center justify-center shrink-0 ${
                    isAi
                      ? 'bg-violet-100 dark:bg-violet-900/30'
                      : perspective === 'seller'
                        ? 'bg-emerald-100 dark:bg-emerald-900/30'
                        : 'bg-indigo-100 dark:bg-indigo-900/30'
                  }`}
                >
                  {isAi ? (
                    <Bot className="w-5 h-5 text-violet-600" />
                  ) : perspective === 'seller' ? (
                    <Store className="w-5 h-5 text-emerald-600" />
                  ) : (
                    <ShoppingBag className="w-5 h-5 text-indigo-600" />
                  )}
                </div>
                <div className="flex-1 min-w-0">
                  <div className="flex items-center gap-2 mb-0.5">
                    <span className={`text-[10px] font-bold uppercase tracking-wide px-1.5 py-0.5 rounded ${badgeClass}`}>
                      {badgeLabel}
                    </span>
                    {isArchived && (
                      <span className="text-[10px] text-slate-400 flex items-center gap-0.5">
                        <Archive className="w-3 h-3" /> Archivée
                      </span>
                    )}
                  </div>
                  <p className="text-sm font-semibold text-slate-900 dark:text-white truncate">{title}</p>
                  {productLine && (
                    <p className="text-[11px] font-medium text-indigo-600 dark:text-indigo-400 truncate">
                      📦 {productLine}
                    </p>
                  )}
                  <p className="text-xs text-slate-500 dark:text-slate-400 truncate mt-0.5">{subtitle}</p>
                </div>
                {unread != null && unread > 0 && (
                  <span className="min-w-[20px] h-5 px-1.5 rounded-full bg-red-500 text-white text-[10px] font-bold flex items-center justify-center shrink-0 mt-1">
                    {unread > 99 ? '99+' : unread}
                  </span>
                )}
              </button>
            );
          })}
      </div>
    </div>
  );
}
