"""
E-mails transactionnels Exprex : commandes / activité.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from app.services.mail import send_email_sync


def send_order_notification_email(
    *,
    to: str,
    order_ref: str,
    status: str,
    product_name: Optional[str] = None,
    amount: Optional[str] = None,
    buyer_name: Optional[str] = None,
    extra_lines: Optional[List[str]] = None,
) -> bool:
    """Notification ponctuelle liée à une commande / demande."""
    subject = f"Exprex - commande {order_ref} ({status})"
    lines = [
        f"Référence : {order_ref}",
        f"Statut : {status}",
    ]
    if product_name:
        lines.append(f"Produit : {product_name}")
    if amount:
        lines.append(f"Montant : {amount}")
    if buyer_name:
        lines.append(f"Client : {buyer_name}")
    if extra_lines:
        lines.extend(extra_lines)
    text = "Bonjour,\n\nMise à jour commande Exprex :\n\n" + "\n".join(lines)
    text += "\n\nConnectez-vous sur https://exprex.vercel.app pour plus de détails.\n\n- Exprex\n"
    html = f"""\
<div style="font-family:system-ui,sans-serif;max-width:480px;margin:0 auto;padding:24px">
  <h2 style="color:#0f172a;font-size:18px">Commande {order_ref}</h2>
  <p style="color:#475569">Statut : <strong>{status}</strong></p>
  <ul style="color:#334155;line-height:1.6">{"".join(f"<li>{l}</li>" for l in lines)}</ul>
  <p><a href="https://exprex.vercel.app" style="color:#4f46e5">Ouvrir Exprex</a></p>
</div>"""
    return send_email_sync(to=to, subject=subject, text_body=text, html_body=html)


def send_messaging_digest_email(
    *,
    to: str,
    display_name: str,
    role_label: str,
    items: List[Dict[str, Any]],
    period_label: str = "24 dernières heures",
) -> bool:
    """
    Résumé groupé des messages messagerie interne.
    items: [{shop_name, product_name, peer_name, count, preview, url?}]
    """
    if not items:
        return True

    subject = f"Exprex - résumé messagerie ({len(items)} conversation(s))"
    lines = []
    for it in items:
        shop = it.get("shop_name") or "Boutique"
        prod = it.get("product_name") or ""
        peer = it.get("peer_name") or it.get("peer_role") or "Contact"
        count = it.get("count") or 1
        preview = (it.get("preview") or "")[:120]
        bit = f"• {shop}"
        if prod:
            bit += f" / {prod}"
        bit += f" - {count} message(s) de {peer}"
        if preview:
            bit += f"\n  « {preview} »"
        lines.append(bit)

    text = (
        f"Bonjour {display_name or ''},\n\n"
        f"Voici le résumé de votre messagerie Exprex ({period_label}, vue {role_label}) :\n\n"
        + "\n".join(lines)
        + "\n\nRépondez sur https://exprex.vercel.app (Messagerie).\n\n- Exprex\n"
    )
    lis = "".join(
        f"<li style='margin-bottom:10px'><strong>{(it.get('shop_name') or 'Boutique')}</strong>"
        f"{(' · ' + it['product_name']) if it.get('product_name') else ''}"
        f"<br/><span style='color:#64748b'>{it.get('count', 1)} msg - "
        f"{(it.get('preview') or '')[:100]}</span></li>"
        for it in items
    )
    html = f"""\
<div style="font-family:system-ui,sans-serif;max-width:520px;margin:0 auto;padding:24px;background:#f8fafc">
  <div style="background:#fff;border-radius:16px;padding:24px;border:1px solid #e2e8f0">
    <p style="margin:0 0 4px;color:#64748b;font-size:12px">Exprex · {period_label}</p>
    <h1 style="margin:0 0 16px;font-size:18px;color:#0f172a">Résumé messagerie</h1>
    <p style="color:#475569;font-size:14px">Vue {role_label}</p>
    <ul style="padding-left:18px;color:#334155">{lis}</ul>
    <p style="margin-top:20px">
      <a href="https://exprex.vercel.app" style="display:inline-block;background:#4f46e5;color:#fff;
        text-decoration:none;padding:10px 18px;border-radius:999px;font-size:13px">Ouvrir la messagerie</a>
    </p>
  </div>
</div>"""
    return send_email_sync(to=to, subject=subject, text_body=text, html_body=html)
