/**
 * Messagerie native acheteur ↔ vendeur (PDF).
 * Ouverture : window.dispatchEvent(new CustomEvent('exprex:open-native-chat', { detail: { product } }))
 * Distinct de ChatAssistModal (assistant IA global).
 */
import React, { useEffect, useRef, useState, useCallback } from 'react';
import { X, Send, Loader2, Bot, User, Archive, Pause, Play } from 'lucide-react';
import {
  messagingApi,
  type Conversation,
  type MessagingMessage,
} from '../services/messaging';
import { useApp } from '../contexts/AppContext';
import { formatPrice } from '../lib/format';
import { logger } from '../lib/logger';

export const EXPREX_OPEN_NATIVE_CHAT = 'exprex:open-native-chat';

export function openNativeChat(product?: any | null) {
  window.dispatchEvent(
    new CustomEvent(EXPREX_OPEN_NATIVE_CHAT, { detail: { product: product ?? null } })
  );
}

const POLL_MS = 2500;

export function NativeChatModal() {
  const { currentUser } = useApp();
  const [isOpen, setIsOpen] = useState(false);
  const [product, setProduct] = useState<any | null>(null);
  const [conversation, setConversation] = useState<Conversation | null>(null);
  const [messages, setMessages] = useState<MessagingMessage[]>([]);
  const [input, setInput] = useState('');
  const [sending, setSending] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const bottomRef = useRef<HTMLDivElement>(null);
  const lastMsgIdRef = useRef<string | null>(null);
  const pollRef = useRef<ReturnType<typeof setInterval> | null>(null);

  // Ouverture via événement
  useEffect(() => {
    const handler = (e: Event) => {
      const detail = (e as CustomEvent).detail || {};
      const p = detail.product || null;
      setProduct(p);
      setIsOpen(true);
      setError(null);
      setMessages([]);
      setConversation(null);
      lastMsgIdRef.current = null;
    };
    window.addEventListener(EXPREX_OPEN_NATIVE_CHAT, handler);
    return () => window.removeEventListener(EXPREX_OPEN_NATIVE_CHAT, handler);
  }, []);

  // Créer / récupérer la conversation
  useEffect(() => {
    if (!isOpen || !product || !currentUser) return;
    let cancelled = false;
    setLoading(true);
    const sellerId = product.seller_id || product.shop_owner_id || product.owner_id;
    if (!sellerId) {
      setError('Impossible d’identifier le vendeur de cette boutique.');
      setLoading(false);
      return;
    }
    messagingApi
      .getOrCreateConversation({
        shop_id: product.shop_id,
        seller_id: sellerId,
        shop_slug: product.shop_slug,
        shop_name: product.shop_name,
        product_id: product.id,
        product_slug: product.slug,
        product_name: product.name,
      })
      .then((conv) => {
        if (cancelled) return;
        setConversation(conv);
      })
      .catch((e) => {
        if (cancelled) return;
        logger.error('native chat create', e);
        setError(
          e?.response?.data?.detail
            ? String(e.response.data.detail)
            : 'Impossible d’ouvrir la conversation.'
        );
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [isOpen, product, currentUser]);

  // Charger + poll les messages
  const loadMessages = useCallback(async (convId: string, after?: string) => {
    try {
      const list = await messagingApi.listMessages(convId, after);
      if (list.length === 0) return;
      setMessages((prev) => {
        const ids = new Set(prev.map((m) => m.id));
        const fresh = list.filter((m) => !ids.has(m.id));
        if (fresh.length === 0) return prev;
        const next = [...prev, ...fresh];
        lastMsgIdRef.current = next[next.length - 1]?.id ?? null;
        return next;
      });
    } catch (e) {
      logger.error('native chat poll', e);
    }
  }, []);

  useEffect(() => {
    if (!conversation?.id || !isOpen) return;
    // Premier chargement
    loadMessages(conversation.id).then(() => {
      // Récupérer aussi les messages déjà présents (sans after)
    });
    // Polling
    pollRef.current = setInterval(() => {
      loadMessages(conversation.id, lastMsgIdRef.current || undefined);
    }, POLL_MS);
    return () => {
      if (pollRef.current) clearInterval(pollRef.current);
    };
  }, [conversation?.id, isOpen, loadMessages]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, isOpen]);

  if (!isOpen) return null;

  const onClose = () => {
    setIsOpen(false);
    if (pollRef.current) clearInterval(pollRef.current);
  };

  const send = async () => {
    const text = input.trim();
    if (!text || sending || !conversation) return;
    setSending(true);
    setError(null);
    setInput('');
    try {
      const msg = await messagingApi.sendMessage(conversation.id, text);
      setMessages((prev) => {
        if (prev.some((m) => m.id === msg.id)) return prev;
        return [...prev, msg];
      });
      lastMsgIdRef.current = msg.id;
      // Le backend peut avoir ajouté une réponse IA → poll immédiat
      setTimeout(() => loadMessages(conversation.id, msg.id), 800);
    } catch (e: any) {
      logger.error('native chat send', e);
      setError(
        e?.response?.data?.detail
          ? String(e.response.data.detail)
          : 'Envoi impossible.'
      );
    } finally {
      setSending(false);
    }
  };

  const isSeller = currentUser?.id === conversation?.seller_id;

  const setMode = async (mode: 'auto' | 'human') => {
    if (!conversation) return;
    try {
      const updated = await messagingApi.updateConversation(conversation.id, { mode });
      setConversation(updated);
    } catch (e) {
      logger.error('set mode', e);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-end sm:items-center justify-center bg-black/40 p-0 sm:p-4">
      <div className="w-full sm:max-w-md h-[85vh] sm:h-[min(80vh,640px)] bg-white dark:bg-slate-900 rounded-t-2xl sm:rounded-2xl shadow-2xl flex flex-col overflow-hidden">
        {/* Header */}
        <div className="px-4 py-3 bg-indigo-600 text-white flex items-center gap-3 shrink-0">
          <div className="flex-1 min-w-0">
            <p className="font-bold text-sm truncate">
              {conversation?.shop_name || product?.shop_name || 'Chat'}
            </p>
            {product && (
              <p className="text-[11px] text-indigo-100 truncate">
                {product.name}
                {product.price != null ? ` · ${formatPrice(product.price)}` : ''}
              </p>
            )}
          </div>
          {isSeller && conversation && (
            <button
              type="button"
              onClick={() => setMode(conversation.mode === 'auto' ? 'human' : 'auto')}
              className="p-1.5 rounded-lg bg-indigo-500/50 hover:bg-indigo-500"
              title={conversation.mode === 'auto' ? 'Passer en mode humain' : 'Réactiver l’IA'}
            >
              {conversation.mode === 'auto' ? (
                <Pause className="w-4 h-4" />
              ) : (
                <Play className="w-4 h-4" />
              )}
            </button>
          )}
          <button type="button" onClick={onClose} className="p-1.5 rounded-lg hover:bg-indigo-500">
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Messages */}
        <div className="flex-1 overflow-y-auto p-3 space-y-2 bg-slate-50 dark:bg-slate-950">
          {loading && (
            <div className="flex justify-center py-8">
              <Loader2 className="w-6 h-6 animate-spin text-indigo-500" />
            </div>
          )}
          {!loading && messages.length === 0 && (
            <p className="text-center text-sm text-slate-500 py-8">
              Démarrez la conversation avec le vendeur.
            </p>
          )}
          {messages.map((m) => {
            const mine =
              (m.sender_role === 'buyer' && currentUser?.id === conversation?.buyer_id) ||
              (m.sender_role === 'seller' && currentUser?.id === conversation?.seller_id);
            const isAi = m.is_ai || m.sender_role === 'ai';
            return (
              <div
                key={m.id}
                className={`flex ${mine ? 'justify-end' : 'justify-start'}`}
              >
                <div
                  className={`max-w-[85%] rounded-2xl px-3 py-2 text-sm ${
                    isAi
                      ? 'bg-violet-100 dark:bg-violet-900/40 text-violet-900 dark:text-violet-100'
                      : mine
                        ? 'bg-indigo-600 text-white'
                        : 'bg-white dark:bg-slate-800 text-slate-800 dark:text-slate-100 border border-slate-200 dark:border-slate-700'
                  }`}
                >
                  {isAi && (
                    <span className="flex items-center gap-1 text-[10px] font-medium opacity-70 mb-0.5">
                      <Bot className="w-3 h-3" /> Assistant boutique
                    </span>
                  )}
                  <p className="whitespace-pre-wrap break-words">{m.content}</p>
                </div>
              </div>
            );
          })}
          <div ref={bottomRef} />
        </div>

        {error && (
          <p className="px-3 py-1 text-xs text-red-600 bg-red-50 dark:bg-red-900/20">
            {error}
          </p>
        )}

        {/* Input */}
        <div className="p-3 border-t border-slate-200 dark:border-slate-700 flex gap-2 shrink-0">
          <input
            type="text"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => e.key === 'Enter' && !e.shiftKey && send()}
            placeholder="Écrire un message…"
            className="flex-1 rounded-xl border border-slate-200 dark:border-slate-600 bg-white dark:bg-slate-800 px-3 py-2 text-sm outline-none focus:ring-2 focus:ring-indigo-500"
            disabled={sending || !conversation}
          />
          <button
            type="button"
            onClick={send}
            disabled={sending || !input.trim() || !conversation}
            className="w-10 h-10 rounded-xl bg-indigo-600 hover:bg-indigo-700 disabled:opacity-50 text-white flex items-center justify-center"
          >
            {sending ? (
              <Loader2 className="w-4 h-4 animate-spin" />
            ) : (
              <Send className="w-4 h-4" />
            )}
          </button>
        </div>
      </div>
    </div>
  );
}
