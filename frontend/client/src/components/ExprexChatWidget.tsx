/**
 * Widget flottant — chat général.
 * Cartes produit inline (pas d'import externe) pour éviter ReferenceError en prod.
 */
import React, { useEffect, useRef, useState } from 'react';
import { MessageCircle, X, Send, Loader2, Bot } from 'lucide-react';
import {
  chatbotApi,
  getStoredSessionId,
  type ChatMessage,
} from '../services/chatbot';
import { useApp } from '../contexts/AppContext';
import { logger } from '../lib/logger';

const MAX_CARDS = 5;

function ProductCardsFromRich({ richJson }: { richJson?: string | null }) {
  if (!richJson) return null;
  let products: Array<{
    id?: string;
    name?: string;
    price?: number;
    slug?: string;
    image?: string;
    shop_name?: string;
    shop_city?: string;
    url?: string;
  }> = [];
  try {
    const data = typeof richJson === 'string' ? JSON.parse(richJson) : richJson;
    if (Array.isArray(data)) products = data;
    else if (Array.isArray(data?.products)) products = data.products;
  } catch {
    return null;
  }
  products = (products || []).filter((p) => p && (p.name || p.slug)).slice(0, MAX_CARDS);
  if (!products.length) return null;

  return (
    <div className="flex flex-col gap-1.5 mt-1.5 w-full">
      {products.map((p, idx) => {
        const href = p.url || (p.slug ? `/product/${p.slug}` : undefined);
        const key = String(p.id || p.slug || p.name || idx);
        const priceLabel =
          p.price != null && p.price !== undefined
            ? `${Number(p.price).toLocaleString('fr-FR')} FCFA`
            : '';
        const inner = (
          <div className="flex items-center gap-2.5 rounded-xl border border-indigo-100 dark:border-indigo-900/50 bg-indigo-50/80 dark:bg-slate-900/80 p-2.5 text-left hover:border-indigo-400 hover:bg-indigo-50 dark:hover:bg-slate-800 transition-colors shadow-sm">
            {p.image ? (
              <img src={p.image} alt="" className="w-12 h-12 rounded-lg object-cover shrink-0 bg-slate-200" />
            ) : (
              <div className="w-12 h-12 rounded-lg bg-indigo-200/60 dark:bg-indigo-900/40 shrink-0 flex items-center justify-center text-indigo-700 text-xs font-bold">
                {(p.name || '?').slice(0, 1).toUpperCase()}
              </div>
            )}
            <div className="min-w-0 flex-1">
              <p className="text-xs font-semibold text-slate-900 dark:text-white truncate">
                {p.name || p.slug}
              </p>
              {priceLabel && (
                <p className="text-[11px] text-indigo-600 dark:text-indigo-400 font-bold">{priceLabel}</p>
              )}
              {(p.shop_name || p.shop_city) && (
                <p className="text-[10px] text-slate-500 truncate">
                  {[p.shop_name, p.shop_city].filter(Boolean).join(' · ')}
                </p>
              )}
            </div>
          </div>
        );
        return href ? (
          <a key={key} href={href} className="block no-underline">{inner}</a>
        ) : (
          <div key={key}>{inner}</div>
        );
      })}
    </div>
  );
}

type Props = {
  userId?: string | null;
  shopId?: string | null;
  shopSlug?: string | null;
  productSlug?: string | null;
  productName?: string | null;
  productPrice?: number | null;
  productId?: string | null;
  productImage?: string | null;
};

export function ExprexChatWidget({
  userId,
  shopId,
  shopSlug,
  productSlug,
  productName,
  productPrice,
  productId,
  productImage,
}: Props) {
  const app = useApp();
  const resolvedUserId = userId ?? app.currentUser?.id ?? null;

  const [open, setOpen] = useState(false);
  const [input, setInput] = useState('');
  const [sending, setSending] = useState(false);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [error, setError] = useState<string | null>(null);
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    const sid = getStoredSessionId();
    if (!sid) return;
    chatbotApi.listMessages(sid).then(setMessages).catch(() => {});
  }, [open]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, open]);

  const send = async () => {
    const text = input.trim();
    if (!text || sending) return;
    setSending(true);
    setError(null);
    setInput('');
    try {
      const res = await chatbotApi.sendMessage({
        message: text,
        user_id: resolvedUserId,
        shop_id: shopId,
        shop_slug: shopSlug,
        product_slug: productSlug,
        product_name: productName,
        product_price: productPrice,
        product_id: productId,
        product_image: productImage,
      });
      setMessages((prev) => [...prev, res.user_message, res.assistant_message]);
    } catch (e: any) {
      logger.error('chat widget', e);
      setError(
        e?.response?.data?.detail
          ? String(e.response.data.detail)
          : 'Assistant indisponible.'
      );
    } finally {
      setSending(false);
    }
  };

  return (
    <>
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        className="fixed bottom-20 right-4 md:bottom-6 md:right-6 z-40 w-14 h-14 rounded-full bg-indigo-600 hover:bg-indigo-700 text-white shadow-lg flex items-center justify-center transition-transform active:scale-95"
        aria-label="Ouvrir l'assistant Exprex"
      >
        {open ? <X className="w-6 h-6" /> : <MessageCircle className="w-6 h-6" />}
      </button>

      {open && (
        <div className="fixed bottom-36 right-4 md:bottom-24 md:right-6 z-40 w-[min(100vw-2rem,380px)] h-[min(70vh,520px)] bg-white dark:bg-slate-900 rounded-2xl shadow-2xl border border-slate-200 dark:border-slate-700 flex flex-col overflow-hidden">
          <div className="px-4 py-3 bg-indigo-600 text-white flex items-center gap-2">
            <Bot className="w-5 h-5" />
            <div>
              <p className="font-bold text-sm">Exprex AI Shopping</p>
              <p className="text-[11px] text-indigo-100">Assistant sur la plateforme</p>
            </div>
          </div>

          <div className="flex-1 overflow-y-auto p-3 space-y-2 bg-slate-50 dark:bg-slate-950">
            {messages.length === 0 && (
              <p className="text-xs text-slate-500 text-center py-8 px-4">
                Bonjour ! Demandez un produit, un budget ou une catégorie.
              </p>
            )}
            {messages.map((m) => (
              <div
                key={m.id}
                className={`flex ${m.role === 'user' ? 'justify-end' : 'justify-start'}`}
              >
                <div
                  className={`max-w-[90%] px-3 py-2 rounded-2xl text-sm ${
                    m.role === 'user'
                      ? 'bg-indigo-600 text-white rounded-br-md'
                      : 'bg-white dark:bg-slate-800 border border-slate-200 dark:border-slate-700 rounded-bl-md space-y-1'
                  }`}
                >
                  <p className="whitespace-pre-wrap break-words">{m.content}</p>
                  {m.role === 'assistant' && (
                    <ProductCardsFromRich richJson={m.rich_json} />
                  )}
                </div>
              </div>
            ))}
            <div ref={bottomRef} />
          </div>

          {error && <p className="px-3 py-1 text-xs text-red-600 bg-red-50">{error}</p>}

          <div className="p-2 border-t border-slate-200 dark:border-slate-700 flex gap-2">
            <input
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={(e) => e.key === 'Enter' && send()}
              placeholder="Votre message…"
              className="flex-1 px-3 py-2 text-sm rounded-xl border border-slate-200 dark:border-slate-600 bg-white dark:bg-slate-800 focus:outline-none focus:border-indigo-400"
            />
            <button
              type="button"
              onClick={send}
              disabled={sending || !input.trim()}
              className="w-10 h-10 rounded-xl bg-indigo-600 hover:bg-indigo-700 disabled:opacity-40 text-white flex items-center justify-center"
            >
              {sending ? <Loader2 className="w-4 h-4 animate-spin" /> : <Send className="w-4 h-4" />}
            </button>
          </div>
        </div>
      )}
    </>
  );
}
