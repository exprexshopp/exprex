/**
 * Inbox globale messagerie (acheteur ou vendeur).
 * Liste + filtres selon le PDF : Toutes, Non lues, En attente, IA, Humain, Archivées.
 */
import React, { useEffect, useState, useCallback } from 'react';
import { MessageCircle, Bot, Archive, Loader2, Search } from 'lucide-react';
import { messagingApi, type Conversation } from '../services/messaging';
import { logger } from '../lib/logger';

type Filter = 'all' | 'unread' | 'pending' | 'ia' | 'human' | 'archived';

const FILTERS: { id: Filter; label: string }[] = [
  { id: 'all', label: 'Toutes' },
  { id: 'unread', label: 'Non lues' },
  { id: 'pending', label: 'En attente' },
  { id: 'ia', label: 'IA' },
  { id: 'human', label: 'Humain' },
  { id: 'archived', label: 'Archivées' },
];

type Props = {
  role: 'buyer' | 'seller';
  onOpenConversation: (conv: Conversation) => void;
};

export function MessagingInbox({ role, onOpenConversation }: Props) {
  const [filter, setFilter] = useState<Filter>('all');
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState('');

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const res = await messagingApi.listConversations({
        role,
        filter: filter === 'all' ? undefined : filter,
      });
      setConversations(res.conversations || []);
    } catch (e) {
      logger.error('inbox load', e);
      setConversations([]);
    } finally {
      setLoading(false);
    }
  }, [role, filter]);

  useEffect(() => {
    load();
  }, [load]);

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
      {/* Search */}
      <div className="p-3 border-b border-slate-100 dark:border-slate-700">
        <div className="relative">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-slate-400" />
          <input
            type="search"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Rechercher une conversation…"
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
              {role === 'buyer'
                ? 'Contactez un vendeur depuis une fiche produit.'
                : 'Les messages de vos clients apparaîtront ici.'}
            </p>
          </div>
        )}
        {!loading &&
          filtered.map((c) => {
            const unread = role === 'seller' ? c.unread_seller : c.unread_buyer;
            const title =
              role === 'seller'
                ? c.product_name || 'Conversation client'
                : c.shop_name || c.shop_slug || 'Boutique';
            const subtitle = c.last_message_preview || 'Aucun message';
            const isArchived = c.status === 'archived';
            const isAi = c.mode === 'auto' || c.last_message_by === 'ai';

            return (
              <button
                key={c.id}
                type="button"
                onClick={() => onOpenConversation(c)}
                className="w-full flex items-center gap-3 px-4 py-3.5 hover:bg-slate-50 dark:hover:bg-slate-700/40 text-left border-b border-slate-50 dark:border-slate-700/50 last:border-0"
              >
                <div
                  className={`w-11 h-11 rounded-xl flex items-center justify-center shrink-0 ${
                    isAi
                      ? 'bg-violet-100 dark:bg-violet-900/40'
                      : 'bg-indigo-100 dark:bg-indigo-900/40'
                  }`}
                >
                  {isAi ? (
                    <Bot className="w-5 h-5 text-violet-600 dark:text-violet-400" />
                  ) : isArchived ? (
                    <Archive className="w-5 h-5 text-slate-500" />
                  ) : (
                    <MessageCircle className="w-5 h-5 text-indigo-600 dark:text-indigo-400" />
                  )}
                </div>
                <div className="flex-1 min-w-0">
                  <div className="flex items-center gap-2">
                    <p className={`text-sm truncate ${unread ? 'font-bold text-slate-900 dark:text-white' : 'font-medium text-slate-800 dark:text-slate-200'}`}>
                      {title}
                    </p>
                    {c.mode === 'auto' && (
                      <span className="text-[10px] px-1.5 py-0.5 rounded bg-violet-100 dark:bg-violet-900/50 text-violet-700 dark:text-violet-300 font-medium">
                        IA
                      </span>
                    )}
                    {isArchived && (
                      <span className="text-[10px] px-1.5 py-0.5 rounded bg-slate-100 dark:bg-slate-700 text-slate-500">
                        Archivée
                      </span>
                    )}
                  </div>
                  <p className="text-xs text-slate-500 truncate mt-0.5">{subtitle}</p>
                  {c.last_message_at && (
                    <p className="text-[10px] text-slate-400 mt-0.5">
                      {formatRelative(c.last_message_at)}
                    </p>
                  )}
                </div>
                {unread > 0 && (
                  <span className="min-w-[22px] h-[22px] px-1.5 rounded-full bg-red-500 text-white text-[11px] font-bold flex items-center justify-center shrink-0">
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

function formatRelative(iso: string) {
  try {
    const d = new Date(iso);
    const now = new Date();
    const diff = (now.getTime() - d.getTime()) / 1000;
    if (diff < 60) return 'À l’instant';
    if (diff < 3600) return `${Math.floor(diff / 60)} min`;
    if (diff < 86400) return `${Math.floor(diff / 3600)} h`;
    if (diff < 604800) return `${Math.floor(diff / 86400)} j`;
    return d.toLocaleDateString('fr-FR', { day: 'numeric', month: 'short' });
  } catch {
    return '';
  }
}
