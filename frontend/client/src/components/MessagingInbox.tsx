/**
 * Inbox messagerie - UI soft / légère.
 * Perspectives vendeur & acheteur.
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
  accountRole?: string | null;
  initialPerspective?: Perspective;
  onOpenConversation: (conv: Conversation, perspective: Perspective) => void;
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
    } catch {
      /* ignore */
    }
  }, [canSell, onUnreadChange]);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const res = await messagingApi.listConversations({
        role: perspective,
        filter: filter === 'all' ? 'all' : filter,
      });
      setConversations(res.conversations || []);
    } catch (e) {
      logger.error('messaging inbox', e);
      setConversations([]);
    } finally {
      setLoading(false);
    }
  }, [perspective, filter]);

  useEffect(() => {
    load();
    loadUnreadBadges();
  }, [load, loadUnreadBadges]);

  useEffect(() => {
    const t = setInterval(() => {
      loadUnreadBadges();
    }, 15000);
    return () => clearInterval(t);
  }, [loadUnreadBadges, conversations]);

  const filtered = conversations.filter((c) => {
    const q = search.trim().toLowerCase();
    if (!q) return true;
    return (
      (c.shop_name || '').toLowerCase().includes(q) ||
      (c.product_name || '').toLowerCase().includes(q) ||
      (c.last_message_preview || '').toLowerCase().includes(q)
    );
  });

  return (
    <div className="bg-white/80 dark:bg-slate-900/60 rounded-[24px] border border-slate-100/90 dark:border-slate-800 shadow-[0_8px_30px_-12px_rgba(15,23,42,0.12)] overflow-hidden">
      {/* Header */}
      <div className="px-4 pt-4 pb-3 border-b border-slate-100/80 dark:border-slate-800/80">
        <div className="flex items-center gap-2 mb-3">
          <div className="w-8 h-8 rounded-full bg-indigo-50 dark:bg-indigo-950/50 flex items-center justify-center">
            <MessageCircle className="w-4 h-4 text-indigo-400" />
          </div>
          <div className="min-w-0 flex-1">
            <p className="text-[14px] font-semibold text-slate-800 dark:text-slate-100">Messages</p>
            <p className="text-[11px] text-slate-400">
              {perspective === 'seller' ? 'Clients de votre boutique' : 'Vos échanges acheteur'}
            </p>
          </div>
        </div>

        {canSell && (
          <div className="flex p-1 rounded-full bg-slate-100/80 dark:bg-slate-800/80 mb-3">
            <button
              type="button"
              onClick={() => setPerspective('seller')}
              className={`flex-1 flex items-center justify-center gap-1.5 py-1.5 rounded-full text-[12px] font-medium transition-all ${
                perspective === 'seller'
                  ? 'bg-white dark:bg-slate-700 text-slate-800 dark:text-white shadow-sm'
                  : 'text-slate-500 hover:text-slate-700'
              }`}
            >
              <Store className="w-3.5 h-3.5" />
              Ma boutique
              {unreadSeller > 0 && (
                <span className="min-w-[16px] h-4 px-1 rounded-full bg-rose-400/90 text-white text-[9px] font-semibold flex items-center justify-center">
                  {unreadSeller > 99 ? '99+' : unreadSeller}
                </span>
              )}
            </button>
            <button
              type="button"
              onClick={() => setPerspective('buyer')}
              className={`flex-1 flex items-center justify-center gap-1.5 py-1.5 rounded-full text-[12px] font-medium transition-all ${
                perspective === 'buyer'
                  ? 'bg-white dark:bg-slate-700 text-slate-800 dark:text-white shadow-sm'
                  : 'text-slate-500 hover:text-slate-700'
              }`}
            >
              <ShoppingBag className="w-3.5 h-3.5" />
              Mes contacts
              {unreadBuyer > 0 && (
                <span className="min-w-[16px] h-4 px-1 rounded-full bg-rose-400/90 text-white text-[9px] font-semibold flex items-center justify-center">
                  {unreadBuyer > 99 ? '99+' : unreadBuyer}
                </span>
              )}
            </button>
          </div>
        )}

        <div className="relative mb-2.5">
          <Search className="w-3.5 h-3.5 text-slate-300 absolute left-3 top-1/2 -translate-y-1/2" />
          <input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Rechercher…"
            className="w-full pl-9 pr-3 py-2 rounded-full bg-slate-50 dark:bg-slate-800/60 border border-transparent focus:border-indigo-200 dark:focus:border-indigo-800 text-[13px] outline-none placeholder:text-slate-300"
          />
        </div>

        <div className="flex gap-1.5 overflow-x-auto pb-0.5 scrollbar-none">
          {FILTERS.map((f) => (
            <button
              key={f.id}
              type="button"
              onClick={() => setFilter(f.id)}
              className={`shrink-0 px-3 py-1 rounded-full text-[11px] font-medium transition-colors ${
                filter === f.id
                  ? 'bg-indigo-50 text-indigo-600 dark:bg-indigo-950/50 dark:text-indigo-300'
                  : 'text-slate-400 hover:text-slate-600 hover:bg-slate-50 dark:hover:bg-slate-800'
              }`}
            >
              {f.label}
            </button>
          ))}
        </div>
      </div>

      {/* List */}
      <div className="max-h-[420px] overflow-y-auto">
        {loading && (
          <div className="flex justify-center py-14">
            <Loader2 className="w-5 h-5 animate-spin text-indigo-300" />
          </div>
        )}
        {!loading && filtered.length === 0 && (
          <div className="text-center py-14 px-6">
            <div className="w-11 h-11 rounded-full bg-slate-50 dark:bg-slate-800 mx-auto mb-3 flex items-center justify-center">
              <MessageCircle className="w-5 h-5 text-slate-300" />
            </div>
            <p className="text-[13px] text-slate-500">Aucune conversation</p>
            <p className="text-[11px] text-slate-400 mt-1 leading-relaxed">
              {perspective === 'buyer'
                ? 'Écrivez à une boutique depuis une fiche produit.'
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
            const productLine =
              c.product_name && perspective === 'buyer'
                ? `${c.product_name}${c.product_price != null ? ` · ${c.product_price} FCFA` : ''}`
                : perspective === 'seller' && c.product_name
                  ? null
                  : c.product_name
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
                className="w-full flex items-start gap-3 px-4 py-3.5 text-left hover:bg-slate-50/80 dark:hover:bg-slate-800/40 transition-colors border-b border-slate-50 dark:border-slate-800/60 last:border-0"
              >
                <div
                  className={`w-10 h-10 rounded-full flex items-center justify-center shrink-0 ${
                    isAi
                      ? 'bg-violet-50 dark:bg-violet-950/40'
                      : perspective === 'seller'
                        ? 'bg-emerald-50 dark:bg-emerald-950/40'
                        : 'bg-indigo-50 dark:bg-indigo-950/40'
                  }`}
                >
                  {isAi ? (
                    <Bot className="w-4.5 h-4.5 text-violet-400" />
                  ) : perspective === 'seller' ? (
                    <Store className="w-4.5 h-4.5 text-emerald-400" />
                  ) : (
                    <ShoppingBag className="w-4.5 h-4.5 text-indigo-400" />
                  )}
                </div>
                <div className="flex-1 min-w-0">
                  <div className="flex items-center gap-2 mb-0.5">
                    <p className="text-[13px] font-semibold text-slate-800 dark:text-slate-100 truncate flex-1">
                      {title}
                    </p>
                    {isArchived && (
                      <Archive className="w-3 h-3 text-slate-300 shrink-0" />
                    )}
                  </div>
                  {productLine && (
                    <p className="text-[11px] text-indigo-400/90 truncate mb-0.5">{productLine}</p>
                  )}
                  <p className="text-[12px] text-slate-400 dark:text-slate-500 truncate">{subtitle}</p>
                </div>
                {unread != null && unread > 0 && (
                  <span className="min-w-[18px] h-[18px] px-1 rounded-full bg-indigo-500 text-white text-[9px] font-semibold flex items-center justify-center shrink-0 mt-1 shadow-sm shadow-indigo-500/20">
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
