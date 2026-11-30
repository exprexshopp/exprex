/**
 * Mini-cartes produit depuis rich_json (max 5).
 * Importé par ChatAssistModal / ExprexChatWidget — doit être déployé avec eux.
 */
import React from 'react';

export const MAX_PRODUCT_CARDS = 5;

export type RichProduct = {
  id?: string;
  name?: string;
  price?: number;
  slug?: string;
  image?: string;
  shop_name?: string;
  shop_city?: string;
  url?: string;
};

export function parseRichProducts(richJson?: string | null): RichProduct[] {
  if (!richJson) return [];
  try {
    const data = typeof richJson === 'string' ? JSON.parse(richJson) : richJson;
    let products: RichProduct[] = [];
    if (Array.isArray(data)) products = data;
    else if (Array.isArray((data as any)?.products)) products = (data as any).products;
    return (products || []).filter((p) => p && (p.name || p.slug)).slice(0, MAX_PRODUCT_CARDS);
  } catch {
    return [];
  }
}

export function ProductCardsFromRich({
  richJson,
  max = MAX_PRODUCT_CARDS,
}: {
  richJson?: string | null;
  max?: number;
}) {
  const products = parseRichProducts(richJson).slice(0, max);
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

export default ProductCardsFromRich;
