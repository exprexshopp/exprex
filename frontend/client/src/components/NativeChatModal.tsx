/**
 * Messagerie native — UI légère / soft.
 * Ouverture fiche produit (getOrCreate) ou inbox (conversation_id).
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

export function openNativeChat(payload?: any | null) {
  window.dispatchEvent(
    new CustomEvent(EXPREX_OPEN_NATIVE_CHAT, { detail: { payload: payload ?? null } })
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

function SoftProductChip({
  name,
  price,
  slug,
  image,
}: {
  name?: string | null;
  price?: number | null;
  slug?: string | null;
  image?: string | null;
}) {
  if (!name && !slug) return null;
  const href = slug ? `/product/${slug}` : undefined;
  const inner = (
    <div className="flex items-center gap-2.5 rounded-2xl bg-white/70 dark:bg-white/10 backdrop-blur-sm border border-white/40 dark:border-white/10 px-2.5 py-2 shadow-sm">
      {image ? (
        <img src={image} alt="" className="w-9 h-9 rounded-xl object-cover shrink-0 bg-slate-100" />
      ) : (
        <div className="w-9 h-9 rounded-xl bg-indigo-50 dark:bg-indigo-500/20 flex items-center justify-center shrink-0">
          <Package className="w-4 h-4 text-indigo-400" />
        </div>
      )}
      <div className="min-w-0 flex-1">
        <p className="text-[12px] font-medium text-slate-800 dark:text-white/90 truncate">{name || slug}</p>
        {price != null && (
          <p className="text-[11px] text-indigo-500/90 font-medium">{formatPrice(price)}</p>
        )}
      </div>
      {href && <ExternalLink className="w-3.5 h-3.5 text-slate-400 shrink-0" />}
    </div>
  );
  return href ? (
    <a href={href} onClick={(e) => e.stopPropagation()} className="block no-underline">
      {inner}
    </a>
  ) : (
    inner
  );
}

function formatTime(iso?: string | null) {
  if (!iso) return '';
  try {
    const d = new Date(iso);
    return d.toLocaleTimeString('fr-FR', { hour: '2-digit', minute: '2-digit' });
  } catch {
    return '';
  }
}

export function NativeChatModal() {
  const { currentUser } = useApp();
  const [isOpen, setIsOpen] = useState(false);
  const [product, setProduct] = useState<any | null>(null);
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [conversation, setConversation] = useState<Conversation | null>(null);
  const [messages, setMessages] = useState<MessagingMessage[]>([]);
  const [input, setInput] = useState('');
  const [sending, setSending] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const bottomRef = useRef<HTMLDivElement>(null);
  const lastMsgIdRef = useRef<string | null>(null);
  const pollRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    const handler = (e: Event) => {
      const raw =
        (e as CustomEvent).detail?.payload ?? (e as CustomEvent).detail?.product ?? null;
      if (!raw) {
        setProduct(null);
        setConversationId(null);
        setIsOpen(true);
        return;
      }
      const convId =
        raw.conversation_id ||
        raw.conversationId ||
        (typeof raw.id === 'string' && String(raw.id).startsWith('conv_') ? raw.id : null);
      if (convId) {
        setConversationId(String(convId));
        setProduct({
          shop_id: raw.shop_id,
          seller_id: raw.seller_id,
          shop_slug: raw.shop_slug,
          shop_name: raw.shop_name,
          id: raw.product_id || raw.id,
          slug: raw.product_slug || raw.slug,
          name: raw.product_name || raw.name,
          price: raw.product_price ?? raw.price,
          image: raw.product_image || raw.image,
        });
      } else {
        setConversationId(null);
        setProduct(raw);
      }
      setConversation(null);
      setMessages([]);
      lastMsgIdRef.current = null;
      setError(null);
      setIsOpen(true);
    };
    window.addEventListener(EXPREX_OPEN_NATIVE_CHAT, handler);
    return () => window.removeEventListener(EXPREX_OPEN_NATIVE_CHAT, handler);
  }, []);

  useEffect(() => {
    if (!isOpen || !currentUser) return;
    let cancelled = false;
    setLoading(true);
    setError(null);

    const loadById = async (id: string) => {
      const conv = await messagingApi.getConversation(id);
      if (cancelled) return;
      setConversation(conv);
      const list = await messagingApi.listMessages(conv.id);
      if (cancelled) return;
      setMessages(list || []);
      if (list?.length) lastMsgIdRef.current = list[list.length - 1].id;
    };

    const loadFromProduct = async () => {
      if (!product) return;
      const sellerId = product.seller_id || product.shop_owner_id || product.owner_id;
      if (!sellerId) {
        setError('Vendeur introuvable pour ce produit.');
        return;
      }
      if (sellerId === currentUser.id) {
        setError(
          'Ouvrez cette conversation depuis Messagerie (Mon espace) pour répondre en tant que vendeur.'
        );
        return;
      }
      if (!product.shop_id) {
        setError('Boutique introuvable.');
        return;
      }
      const pp = productPayload(product);
      const conv = await messagingApi.getOrCreateConversation({
        shop_id: product.shop_id,
        seller_id: sellerId,
        shop_slug: product.shop_slug,
        shop_name: product.shop_name,
        ...pp,
      });
      if (cancelled) return;
      setConversation(conv);
      const list = await messagingApi.listMessages(conv.id);
      if (cancelled) return;
      setMessages(list || []);
      if (list?.length) lastMsgIdRef.current = list[list.length - 1].id;
    };

    (async () => {
      try {
        if (conversationId) await loadById(conversationId);
        else if (product) await loadFromProduct();
      } catch (e: any) {
        logger.error('native chat open', e);
        if (!cancelled) {
          setError(
            e?.response?.data?.detail
              ? String(e.response.data.detail)
              : 'Erreur messagerie'
          );
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();

    return () => {
      cancelled = true;
    };
  }, [isOpen, product, conversationId, currentUser]);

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
      /* soft */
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

  useEffect(() => {
    if (isOpen && !loading) setTimeout(() => inputRef.current?.focus(), 120);
  }, [isOpen, loading, conversation]);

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
        productPayload(product)
      );
      setMessages((prev) => {
        if (prev.some((m) => m.id === msg.id)) return prev;
        return [...prev, msg];
      });
      lastMsgIdRef.current = msg.id;
    } catch (e: any) {
      logger.error('native chat send', e);
      setError(
        e?.response?.data?.detail ? String(e.response.data.detail) : 'Envoi impossible'
      );
    } finally {
      setSending(false);
    }
  };

  if (!isOpen) return null;

  const headerName =
    conversation?.product_name || product?.name || product?.product_name || null;
  const headerPrice =
    conversation?.product_price != null
      ? conversation.product_price
      : product?.price ?? product?.product_price;
  const headerSlug = conversation?.product_slug || product?.slug || product?.product_slug;
  const headerImage = conversation?.product_image || product?.image || product?.product_image;
  const headerShop = conversation?.shop_name || product?.shop_name;
  const isSellerView =
    !!currentUser && !!conversation && currentUser.id === conversation.seller_id;

  return (
    <div className="fixed inset-0 z-50 flex items-end sm:items-center justify-center p-0 sm:p-6">
      <div
        className="absolute inset-0 bg-slate-900/25 dark:bg-black/50 backdrop-blur-[2px]"
        onClick={onClose}
      />
      <div className="relative w-full max-w-[420px] bg-[#f7f8fa] dark:bg-slate-950 rounded-t-[28px] sm:rounded-[28px] shadow-[0_20px_60px_-15px_rgba(15,23,42,0.25)] overflow-hidden flex flex-col max-h-[92vh] sm:max-h-[82vh] border border-white/60 dark:border-slate-800">
        {/* Header soft */}
        <div className="shrink-0 px-4 pt-3 pb-3 bg-white/80 dark:bg-slate-900/80 backdrop-blur-md border-b border-slate-100/80 dark:border-slate-800">
          <div className="flex items-center gap-3 mb-2.5">
            <div className="w-9 h-9 rounded-full bg-gradient-to-br from-indigo-100 to-violet-100 dark:from-indigo-900/40 dark:to-violet-900/40 flex items-center justify-center shrink-0">
              <span className="text-sm font-semibold text-indigo-600 dark:text-indigo-300">
                {(headerShop || 'E').slice(0, 1).toUpperCase()}
              </span>
            </div>
            <div className="min-w-0 flex-1">
              <p className="text-[14px] font-semibold text-slate-800 dark:text-slate-100 truncate leading-tight">
                {isSellerView ? 'Client' : headerShop || 'Messagerie'}
              </p>
              <p className="text-[11px] text-slate-400 dark:text-slate-500 truncate">
                {isSellerView ? 'Réponse vendeur' : 'Discussion boutique'}
                {conversation ? ' · en ligne' : ''}
              </p>
            </div>
            <button
              type="button"
              onClick={onClose}
              className="w-8 h-8 rounded-full bg-slate-100/80 dark:bg-slate-800 hover:bg-slate-200/80 dark:hover:bg-slate-700 flex items-center justify-center transition-colors"
            >
              <X className="w-4 h-4 text-slate-500" />
            </button>
          </div>
          {(headerName || headerSlug) && (
            <SoftProductChip
              name={headerName}
              price={headerPrice}
              slug={headerSlug}
              image={headerImage}
            />
          )}
        </div>

        {/* Thread */}
        <div className="flex-1 overflow-y-auto px-3 py-4 space-y-1.5 min-h-[220px]">
          {loading && (
            <div className="flex justify-center py-12">
              <Loader2 className="w-5 h-5 animate-spin text-indigo-300" />
            </div>
          )}
          {!loading && messages.length === 0 && (
            <div className="text-center py-12 px-6">
              <div className="w-12 h-12 rounded-full bg-white dark:bg-slate-900 shadow-sm mx-auto mb-3 flex items-center justify-center">
                <Package className="w-5 h-5 text-slate-300" />
              </div>
              <p className="text-[13px] text-slate-500 dark:text-slate-400 leading-relaxed">
                Commencez la discussion.
                <br />
                <span className="text-slate-400 text-[12px]">Messages privés entre vous et la boutique.</span>
              </p>
            </div>
          )}
          {messages.map((m) => {
            if (m.sender_role === 'system') {
              return (
                <div key={m.id} className="flex justify-center py-2">
                  <span className="text-[10px] text-slate-400 bg-white/70 dark:bg-slate-900/60 px-3 py-1 rounded-full border border-slate-100 dark:border-slate-800">
                    {m.content}
                  </span>
                </div>
              );
            }
            const mine = m.sender_id
              ? m.sender_id === currentUser?.id
              : (m.sender_role === 'buyer' && currentUser?.id === conversation?.buyer_id) ||
                (m.sender_role === 'seller' && currentUser?.id === conversation?.seller_id);
            const isAi = m.is_ai || m.sender_role === 'ai';
            return (
              <div
                key={m.id}
                className={`flex ${mine ? 'justify-end' : 'justify-start'} px-0.5`}
              >
                <div
                  className={`max-w-[82%] px-3.5 py-2 text-[13.5px] leading-relaxed shadow-sm ${
                    isAi
                      ? 'rounded-2xl rounded-bl-md bg-violet-50 dark:bg-violet-950/40 text-violet-900 dark:text-violet-100 border border-violet-100/80 dark:border-violet-900/40'
                      : mine
                        ? 'rounded-2xl rounded-br-md bg-indigo-500 text-white shadow-indigo-500/10'
                        : 'rounded-2xl rounded-bl-md bg-white dark:bg-slate-900 text-slate-700 dark:text-slate-200 border border-slate-100/90 dark:border-slate-800'
                  }`}
                >
                  {isAi && (
                    <span className="flex items-center gap-1 text-[10px] font-medium text-violet-400 mb-0.5">
                      <Bot className="w-3 h-3" /> Assistant
                    </span>
                  )}
                  {m.product_name && !isAi && (
                    <p
                      className={`text-[10px] mb-0.5 truncate ${
                        mine ? 'text-indigo-100/90' : 'text-slate-400'
                      }`}
                    >
                      {m.product_name}
                      {m.product_price != null ? ` · ${formatPrice(m.product_price)}` : ''}
                    </p>
                  )}
                  <p className="whitespace-pre-wrap break-words">{m.content}</p>
                  <p
                    className={`text-[9px] mt-1 text-right ${
                      mine ? 'text-indigo-100/70' : 'text-slate-300 dark:text-slate-600'
                    }`}
                  >
                    {formatTime(m.created_at)}
                  </p>
                </div>
              </div>
            );
          })}
          <div ref={bottomRef} />
        </div>

        {error && (
          <p className="mx-3 mb-1 text-[11px] text-rose-500 bg-rose-50 dark:bg-rose-950/30 rounded-xl px-3 py-1.5">
            {error}
          </p>
        )}

        {/* Composer soft */}
        <div className="shrink-0 p-3 pt-2 bg-white/90 dark:bg-slate-900/90 backdrop-blur-md border-t border-slate-100/80 dark:border-slate-800">
          <div className="flex items-center gap-2 bg-slate-100/80 dark:bg-slate-800/80 rounded-full pl-4 pr-1.5 py-1.5">
            <input
              ref={inputRef}
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={(e) => e.key === 'Enter' && !e.shiftKey && send()}
              placeholder="Message…"
              className="flex-1 bg-transparent text-[13.5px] text-slate-700 dark:text-slate-100 placeholder:text-slate-400 outline-none min-w-0"
              disabled={sending || !conversation}
            />
            <button
              type="button"
              onClick={send}
              disabled={sending || !input.trim() || !conversation}
              className="w-9 h-9 rounded-full bg-indigo-500 hover:bg-indigo-600 disabled:bg-slate-300 dark:disabled:bg-slate-700 text-white flex items-center justify-center transition-colors shadow-sm shadow-indigo-500/20 disabled:shadow-none"
            >
              {sending ? (
                <Loader2 className="w-4 h-4 animate-spin" />
              ) : (
                <Send className="w-3.5 h-3.5" />
              )}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
