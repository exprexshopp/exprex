/**
 * Messagerie native acheteur ↔ vendeur.
 * Phase A+B : carte produit sticky + séparateurs système au changement de produit.
 */
import React, { useEffect, useRef, useState, useCallback } from 'react';
import { X, Send, Loader2, Bot, ExternalLink, Package } from 'lucide-react';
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

function productPayload(p: any | null) {
  if (!p) return undefined;
  return {
    product_id: p.id || p.product_id,
    product_slug: p.slug || p.product_slug,
    product_name: p.name || p.product_name,
    product_price: p.price != null ? Number(p.price) : p.product_price,
    product_image: p.image || p.product_image,
  };
}

function ProductCard({
  name,
  price,
  slug,
  image,
  compact,
}: {
  name?: string | null;
  price?: number | null;
  slug?: string | null;
  image?: string | null;
  compact?: boolean;
}) {
  if (!name && !slug) return null;
  const href = slug ? `/product/${slug}` : undefined;
  return (
    <div
      className={`flex items-center gap-2 rounded-xl border border-indigo-200/60 dark:border-indigo-800 bg-white/10 ${
        compact ? 'px-2 py-1.5' : 'px-3 py-2'
      }`}
    >
      {image ? (
        <img src={image} alt="" className="w-10 h-10 rounded-lg object-cover shrink-0 bg-white/20" />
      ) : (
        <div className="w-10 h-10 rounded-lg bg-white/20 flex items-center justify-center shrink-0">
          <Package className="w-5 h-5 text-indigo-100" />
        </div>
      )}
      <div className="min-w-0 flex-1">
        <p className={`font-semibold truncate ${compact ? 'text-xs' : 'text-sm'} text-white`}>
          {name || slug}
        </p>
        {price != null && (
          <p className="text-[11px] text-indigo-100">{formatPrice(price)}</p>
        )}
      </div>
      {href && (
        <a
          href={href}
          onClick={(e) => e.stopPropagation()}
          className="shrink-0 p-1.5 rounded-lg bg-white/15 hover:bg-white/25"
          title="Voir la fiche produit"
        >
          <ExternalLink className="w-3.5 h-3.5 text-white" />
        </a>
      )}
    </div>
  );
}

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

  useEffect(() => {
    if (!isOpen || !product || !currentUser) return;
    let cancelled = false;
    setLoading(true);
    const sellerId = product.seller_id || product.shop_owner_id || product.owner_id;
    if (!sellerId) {
      setError("Impossible d'identifier le vendeur de cette boutique.");
      setLoading(false);
      return;
    }
    const pp = productPayload(product);
    messagingApi
      .getOrCreateConversation({
        shop_id: product.shop_id,
        seller_id: sellerId,
        shop_slug: product.shop_slug,
        shop_name: product.shop_name,
        ...pp,
      })
      .then(async (conv) => {
        if (cancelled) return;
        setConversation(conv);
        const list = await messagingApi.listMessages(conv.id);
        if (cancelled) return;
        setMessages(list || []);
        if (list?.length) lastMsgIdRef.current = list[list.length - 1].id;
      })
      .catch((e) => {
        logger.error('native chat create', e);
        if (!cancelled) setError(e?.response?.data?.detail ? String(e.response.data.detail) : 'Erreur messagerie');
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [isOpen, product, currentUser]);

  const refreshMessages = useCallback(async () => {
    if (!conversation) return;
    try {
      const after = lastMsgIdRef.current || undefined;
      const list = await messagingApi.listMessages(conversation.id, after);
      if (list && list.length) {
        setMessages((prev) => {
          const ids = new Set(prev.map((m) => m.id));
          const merged = [...prev];
          for (const m of list) {
            if (!ids.has(m.id)) merged.push(m);
          }
          return merged;
        });
        lastMsgIdRef.current = list[list.length - 1].id;
      }
    } catch {
      /* poll soft fail */
    }
  }, [conversation]);

  useEffect(() => {
    if (!isOpen || !conversation) return;
    pollRef.current = setInterval(refreshMessages, POLL_MS);
    return () => {
      if (pollRef.current) clearInterval(pollRef.current);
    };
  }, [isOpen, conversation, refreshMessages]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, isOpen]);

  const onClose = () => {
    setIsOpen(false);
    if (pollRef.current) clearInterval(pollRef.current);
  };

  const send = async () => {
    const text = input.trim();
    if (!text || !conversation || sending) return;
    setSending(true);
    setError(null);
    setInput('');
    try {
      const msg = await messagingApi.sendMessage(
        conversation.id,
        text,
        productPayload(product) || {
          product_id: conversation.product_id || undefined,
          product_slug: conversation.product_slug || undefined,
          product_name: conversation.product_name || undefined,
          product_price: conversation.product_price ?? undefined,
          product_image: conversation.product_image || undefined,
        }
      );
      setMessages((prev) => [...prev, msg]);
      lastMsgIdRef.current = msg.id;
      // refresh conv context from local product
      if (product) {
        setConversation((c) =>
          c
            ? {
                ...c,
                product_id: product.id || c.product_id,
                product_slug: product.slug || c.product_slug,
                product_name: product.name || c.product_name,
                product_price: product.price != null ? Number(product.price) : c.product_price,
                product_image: product.image || c.product_image,
              }
            : c
        );
      }
    } catch (e: any) {
      logger.error('native chat send', e);
      setError(e?.response?.data?.detail ? String(e.response.data.detail) : 'Envoi impossible');
    } finally {
      setSending(false);
    }
  };

  if (!isOpen) return null;

  const isSeller =
    !!currentUser &&
    !!conversation &&
    currentUser.id === conversation.seller_id;

  const headerName =
    conversation?.product_name || product?.name || null;
  const headerPrice =
    conversation?.product_price ?? (product?.price != null ? Number(product.price) : null);
  const headerSlug = conversation?.product_slug || product?.slug || null;
  const headerImage = conversation?.product_image || product?.image || null;

  return (
    <div className="fixed inset-0 z-50 flex items-end sm:items-center justify-center bg-black/40 p-0 sm:p-4">
      <div className="w-full sm:max-w-md h-[85vh] sm:h-[min(80vh,640px)] bg-white dark:bg-slate-900 rounded-t-2xl sm:rounded-2xl shadow-2xl flex flex-col overflow-hidden">
        {/* Header boutique + produit */}
        <div className="px-4 py-3 bg-indigo-600 text-white shrink-0 space-y-2">
          <div className="flex items-center gap-3">
            <div className="flex-1 min-w-0">
              <p className="font-bold text-sm truncate">
                {conversation?.shop_name || product?.shop_name || 'Chat'}
              </p>
              <p className="text-[10px] text-indigo-200">
                {isSeller ? 'Vue vendeur' : 'Vue acheteur'}
              </p>
            </div>
            <button type="button" onClick={onClose} className="p-1.5 rounded-lg hover:bg-indigo-500">
              <X className="w-5 h-5" />
            </button>
          </div>
          {(headerName || headerSlug) && (
            <ProductCard
              name={headerName}
              price={headerPrice}
              slug={headerSlug}
              image={headerImage}
            />
          )}
        </div>

        {/* Messages */}
        <div className="flex-1 overflow-y-auto p-3 space-y-2 bg-slate-50 dark:bg-slate-950">
          {loading && (
            <div className="flex justify-center py-8">
              <Loader2 className="w-6 h-6 animate-spin text-indigo-500" />
            </div>
          )}
          {!loading && messages.length === 0 && (
            <p className="text-center text-sm text-slate-400 py-8">
              Décrivez votre besoin — le vendeur (ou l’assistant boutique) vous répondra ici.
            </p>
          )}
          {messages.map((m) => {
            if (m.sender_role === 'system') {
              return (
                <div key={m.id} className="flex flex-col items-center gap-1 py-2">
                  <div className="flex items-center gap-2 w-full max-w-[95%]">
                    <div className="flex-1 h-px bg-slate-200 dark:bg-slate-700" />
                    <span className="text-[10px] font-medium text-slate-500 uppercase tracking-wide shrink-0">
                      Produit
                    </span>
                    <div className="flex-1 h-px bg-slate-200 dark:bg-slate-700" />
                  </div>
                  <div className="w-full max-w-[95%] rounded-xl bg-indigo-50 dark:bg-indigo-950/40 border border-indigo-100 dark:border-indigo-900 px-3 py-2">
                    <p className="text-xs font-semibold text-indigo-800 dark:text-indigo-200 text-center">
                      {m.content}
                    </p>
                    {(m.product_name || m.product_slug) && (
                      <div className="mt-1.5 flex items-center justify-center gap-2">
                        {m.product_image && (
                          <img
                            src={m.product_image}
                            alt=""
                            className="w-8 h-8 rounded object-cover"
                          />
                        )}
                        {m.product_slug && (
                          <a
                            href={`/product/${m.product_slug}`}
                            className="text-[11px] text-indigo-600 dark:text-indigo-400 font-medium inline-flex items-center gap-1"
                          >
                            Voir la fiche <ExternalLink className="w-3 h-3" />
                          </a>
                        )}
                      </div>
                    )}
                  </div>
                </div>
              );
            }

            const mine =
              (m.sender_role === 'buyer' && currentUser?.id === conversation?.buyer_id) ||
              (m.sender_role === 'seller' && currentUser?.id === conversation?.seller_id);
            const isAi = m.is_ai || m.sender_role === 'ai';
            return (
              <div key={m.id} className={`flex ${mine ? 'justify-end' : 'justify-start'}`}>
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
                  {m.product_name && !isAi && (
                    <p
                      className={`text-[10px] mb-0.5 truncate ${
                        mine ? 'text-indigo-100' : 'text-slate-400'
                      }`}
                    >
                      📦 {m.product_name}
                      {m.product_price != null ? ` · ${formatPrice(m.product_price)}` : ''}
                    </p>
                  )}
                  <p className="whitespace-pre-wrap break-words">{m.content}</p>
                </div>
              </div>
            );
          })}
          <div ref={bottomRef} />
        </div>

        {error && (
          <p className="px-3 py-1 text-xs text-red-600 bg-red-50 dark:bg-red-900/20">{error}</p>
        )}

        <div className="p-3 border-t border-slate-200 dark:border-slate-700 flex gap-2 shrink-0">
          <input
            type="text"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => e.key === 'Enter' && !e.shiftKey && send()}
            placeholder={
              headerName ? `Message à propos de « ${headerName} »…` : 'Écrire un message…'
            }
            className="flex-1 rounded-xl border border-slate-200 dark:border-slate-600 bg-white dark:bg-slate-800 px-3 py-2 text-sm outline-none focus:ring-2 focus:ring-indigo-500"
            disabled={sending || !conversation}
          />
          <button
            type="button"
            onClick={send}
            disabled={sending || !input.trim() || !conversation}
            className="w-10 h-10 rounded-xl bg-indigo-600 hover:bg-indigo-700 disabled:opacity-50 text-white flex items-center justify-center"
          >
            {sending ? <Loader2 className="w-4 h-4 animate-spin" /> : <Send className="w-4 h-4" />}
          </button>
        </div>
      </div>
    </div>
  );
}
