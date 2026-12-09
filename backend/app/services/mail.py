"""
Messagerie e-mail Exprex — envoi simple via SMTP (stdlib uniquement).

Aucun service tiers (pas de Resend, SendGrid, etc.).
Configure ton serveur SMTP (Gmail app password, OVH, cPanel, Mailcow…).

Variables :
  MAIL_FROM=Exprex <noreply@ton-domaine.com>
  SMTP_HOST=smtp.ton-domaine.com
  SMTP_PORT=587
  SMTP_USER=...
  SMTP_PASSWORD=...
  SMTP_TLS=true          # STARTTLS (587)
  SMTP_SSL=false         # SSL direct (465) si true
  MAIL_DEBUG=false       # true = log console sans envoi réel
"""
from __future__ import annotations

import logging
import smtplib
import ssl
from email.message import EmailMessage
from typing import Optional

from app.config import settings

logger = logging.getLogger("exprex.mail")


def _from_header() -> str:
    return (getattr(settings, "MAIL_FROM", None) or "Exprex <noreply@exprex.local>").strip()


def _bool(val, default: bool = False) -> bool:
    if val is None:
        return default
    return str(val).strip().lower() in ("1", "true", "yes", "on")


def send_email_sync(
    *,
    to: str,
    subject: str,
    text_body: str,
    html_body: Optional[str] = None,
) -> bool:
    """
    Envoie un e-mail via SMTP.
    Retourne True si accepté par le serveur.
    """
    to = (to or "").strip()
    if not to or "@" not in to:
        logger.error("destinataire invalide: %r", to)
        return False

    debug = _bool(getattr(settings, "MAIL_DEBUG", False))
    host = (getattr(settings, "SMTP_HOST", None) or "").strip()

    # Mode dev : pas de SMTP configuré → console uniquement
    if debug or not host:
        logger.info("[Exprex Mail] to=%s subject=%s\n%s", to, subject, text_body)
        print(f"\n========== Exprex Mail ==========\nÀ: {to}\nSujet: {subject}\n\n{text_body}\n================================\n")
        if not host:
            # En prod sans SMTP ce serait un échec ; en dev on considère OK
            if _bool(getattr(settings, "DEBUG", True), True):
                return True
            logger.error("SMTP_HOST non configuré")
            return False
        if debug:
            return True

    port = int(getattr(settings, "SMTP_PORT", 587) or 587)
    user = (getattr(settings, "SMTP_USER", None) or "").strip()
    password = getattr(settings, "SMTP_PASSWORD", None) or ""
    use_tls = _bool(getattr(settings, "SMTP_TLS", True), True)
    use_ssl = _bool(getattr(settings, "SMTP_SSL", False), False)

    msg = EmailMessage()
    msg["From"] = _from_header()
    msg["To"] = to
    msg["Subject"] = subject
    msg.set_content(text_body or "")
    if html_body:
        msg.add_alternative(html_body, subtype="html")

    try:
        if use_ssl:
            context = ssl.create_default_context()
            with smtplib.SMTP_SSL(host, port, timeout=25, context=context) as smtp:
                if user:
                    smtp.login(user, password)
                smtp.send_message(msg)
        else:
            with smtplib.SMTP(host, port, timeout=25) as smtp:
                smtp.ehlo()
                if use_tls:
                    context = ssl.create_default_context()
                    smtp.starttls(context=context)
                    smtp.ehlo()
                if user:
                    smtp.login(user, password)
                smtp.send_message(msg)
        logger.info("mail envoyé → %s (%s)", to, subject)
        return True
    except Exception as e:
        logger.exception("échec envoi SMTP: %s", e)
        return False


async def send_email(
    *,
    to: str,
    subject: str,
    text_body: str,
    html_body: Optional[str] = None,
) -> bool:
    """API async (compatible FastAPI) — délègue au SMTP synchrone."""
    return send_email_sync(
        to=to, subject=subject, text_body=text_body, html_body=html_body
    )


def otp_email_content(
    *, code: str, minutes: int, app_name: str = "Exprex"
) -> tuple[str, str, str]:
    """Sujet + corps texte + HTML pour un code de vérification."""
    subject = f"{app_name} — votre code de vérification"
    text = (
        f"Bonjour,\n\n"
        f"Votre code de vérification {app_name} est : {code}\n\n"
        f"Il expire dans {minutes} minutes. Ne le partagez avec personne.\n"
        f"Si vous n'êtes pas à l'origine de cette demande, ignorez cet e-mail.\n\n"
        f"— L'équipe {app_name}\n"
    )
    html = f"""\
<!DOCTYPE html>
<html><body style="font-family:system-ui,-apple-system,sans-serif;background:#f7f8fa;padding:24px">
  <div style="max-width:420px;margin:0 auto;background:#fff;border-radius:16px;padding:28px;border:1px solid #eef0f4">
    <p style="margin:0 0 8px;color:#64748b;font-size:13px">{app_name}</p>
    <h1 style="margin:0 0 16px;font-size:18px;color:#0f172a">Code de vérification</h1>
    <p style="margin:0 0 20px;color:#475569;font-size:14px;line-height:1.5">
      Entrez ce code pour confirmer votre adresse e-mail.
      Il expire dans <strong>{minutes} min</strong>.
    </p>
    <div style="text-align:center;margin:24px 0">
      <span style="display:inline-block;letter-spacing:8px;font-size:28px;font-weight:700;color:#4f46e5;background:#eef2ff;padding:12px 20px;border-radius:12px">{code}</span>
    </div>
    <p style="margin:0;color:#94a3b8;font-size:12px;line-height:1.4">
      Si vous n'avez pas demandé ce code, ignorez cet e-mail.
    </p>
  </div>
</body></html>
"""
    return subject, text, html
