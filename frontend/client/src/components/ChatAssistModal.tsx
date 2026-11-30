/**
 * Modal assistant IA (chat plateforme).
 * ProductCardsFromRich est défini ICI (pas d'import externe) pour éviter
 * "ProductCardsFromRich is not defined" si le fichier séparé manque au build.
 */
import React, { useEffect, useRef, useState } from 'react';
import { X, Bot, Send, Loader2 } from 'lucide-react';
import { Product } from '../types';
import { formatPrice } from '../lib/format';
import { chatbotApi, type ChatMessage } from '../services/chatbot';
import { useApp } from '../contexts/AppContext';
import { logger } from '../lib/logger';

export const EXPREX_OPEN_CHAT = 'exprex:open-chat';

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
              <img
                src={p.image}
                alt=""
                className="w-12 h-12 rounded-lg object-cover shrink-0 bg-slate-200"
              />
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
                <p className="text-[11px] text-indigo-600 dark:text-indigo-400 font-bold">
                  {priceLabel}
                </p>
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
          <a key={key} href={href} className="block no-underline">
            {inner}
          </a>
        ) : (
          <div key={key}>{inner}</div>
        );
      })}
    </div>
  );
}

export function openExprexChat(product?: Product | null) {
  window.dispatchEvent(
    new CustomEvent(EXPREX_OPEN_CHAT, { detail: { product: product ?? null } })
  );
}

export function ChatAssistModal() {
  const { currentUser } = useApp();
  const [isOpen, setIsOpen] = useState(false);
  const [product, setProduct] = useState<Product | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState('');
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const handler = (e: Event) => {
      const detail = (e as CustomEvent).detail || {};
      const p = (detail.product as Product) || null;
      setProduct(p);
      setIsOpen(true);
      setError(null);
      if (p) {
        setMessages([
          {
            id: 'local_intro',
            session_id: '',
            role: 'assistant',
            content:
              `Je peux vous aider au sujet de « ${p.name} » (${formatPrice(p.price)})` +
              (p.shop_name ? ` · ${p.shop_name}` : '') +
              `. Posez une question (similaires, budget…).`,
          },
        ]);
        setInput(
          `Je m'intéresse à « ${p.name} » à ${formatPrice(p.price)}. Que me conseillez-vous ?`
        );
      } else {
        setMessages([]);
        setInput('');
      }
    };
    window.addEventListener(EXPREX_OPEN_CHAT, handler);
    return () => window.removeEventListener(EXPREX_OPEN_CHAT, handler);
  }, []);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, isOpen]);

  if (!isOpen) return null;

  const onClose = () => setIsOpen(false);

  const send = async () => {
    const text = input.trim();
    if (!text || sending) return;
    setSending(true);
    setError(null);
    setInput('');
    try {
      const res = await chatbotApi.sendMessage({
        message: text,
        user_id: currentUser?.id,
        shop_id: product?.shop_id,
        shop_slug: product?.shop_slug,
        product_slug: product?.slug,
        product_name: product?.name,
        product_price: product?.price,
        product_description: (product as any)?.description,
        product_id: product?.id,
        product_image: product?.image,
      });
      setMessages((prev) => {
        const withoutLocal = prev.filter((m) => !String(m.id).startsWith('local_'));
        return [...withoutLocal, res.user_message, res.assistant_message];
      });
    } catch (e: any) {
      logger.error('chat assist modal', e);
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
    <div className="fixed inset-0 z-50 flex items-end sm:items-center justify-center p-4">
      <div className="absolute inset-0 bg-black/60 backdrop-blur-sm" onClick={onClose} />
      <div className="relative w-full max-w-md bg-white dark:bg-slate-900 rounded-3xl shadow-2xl overflow-hidden flex flex-col max-h-[85vh]">
        <div className="bg-gradient-to-r from-indigo-700 to-indigo-500 p-5 shrink-0">
          <div className="flex items-center justify-between mb-3">
            <div className="flex items-center gap-2">
              <div className="w-8 h-8 bg-white/20 rounded-full flex items-center justify-center">
                <Bot className="w-5 h-5 text-white" />
              </div>
              <span className="text-white font-bold">Assistant Exprex</span>
            </div>
            <button
              type="button"
              onClick={onClose}
              className="p-1.5 rounded-full bg-white/20 hover:bg-white/30 transition-colors"
            >
              <X className="w-4 h-4 text-white" />
            </button>
          </div>
          {product && (
            <div className="flex gap-3 bg-white/10 rounded-2xl p-3">
              {product.image && (
                <img
                  src={product.image}
                  alt=""
                  className="w-14 h-14 rounded-xl object-cover shrink-0"
                />
              )}
              <div className="min-w-0">
                <p className="text-white font-semibold text-sm line-clamp-2">{product.name}</p>
                <p className="text-indigo-100 text-xs mt-0.5">{product.shop_name}</p>
                <p className="text-white font-bold text-base mt-1">{formatPrice(product.price)}</p>
              </div>
            </div>
          )}
          {!product && (
            <p className="text-indigo-100 text-xs">Assistant sur toute la plateforme</p>
          )}
        </div>

        <div className="flex-1 overflow-y-auto p-4 space-y-2 bg-slate-50 dark:bg-slate-950 min-h-[180px]">
          {messages.length === 0 && (
            <p className="text-xs text-slate-500 text-center py-6">
              Demandez un produit, un budget ou une catégorie.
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
                    : 'bg-white dark:bg-slate-800 border border-slate-200 dark:border-slate-700 rounded-bl-md space-y-2'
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

        {error && (
          <p className="px-4 py-1 text-xs text-red-600 bg-red-50 dark:bg-red-900/20">{error}</p>
        )}

        <div className="p-3 border-t border-slate-200 dark:border-slate-700 flex gap-2 shrink-0">
          <input
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => e.key === 'Enter' && send()}
            placeholder="Votre message…"
            className="flex-1 px-3 py-2.5 text-sm rounded-xl border border-slate-200 dark:border-slate-600 bg-white dark:bg-slate-800 focus:outline-none focus:border-indigo-400"
          />
          <button
            type="button"
            onClick={send}
            disabled={sending || !input.trim()}
            className="w-11 h-11 rounded-xl bg-indigo-600 hover:bg-indigo-700 disabled:opacity-40 text-white flex items-center justify-center"
          >
            {sending ? <Loader2 className="w-4 h-4 animate-spin" /> : <Send className="w-4 h-4" />}
          </button>
        </div>
        <p className="px-4 pb-3 text-[10px] text-slate-400 text-center">
          Assistant plateforme · la commande vendeur reste via WhatsApp
        </p>
      </div>
    </div>
  );
}
