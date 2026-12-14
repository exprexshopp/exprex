"""
Messagerie e-mail Exprex.

Priorité :
  1. API HTTP Brevo (BREVO_API_KEY) — fiable sur Vercel serverless
  2. SMTP (SMTP_HOST / USER / PASSWORD) — fallback
  3. MAIL_DEBUG / console — dev

Variables :
  BREVO_API_KEY=xkeysib-...
  MAIL_FROM=Exprex <exprexshopp1@gmail.com>
  SMTP_HOST=smtp-relay.brevo.com
  SMTP_PORT=587
  SMTP_USER=...
  SMTP_PASSWORD=...
  SMTP_TLS=true
  MAIL_DEBUG=false
"""
from __future__ import annotations

import logging
import re
import smtplib
import ssl
from email.message import EmailMessage
from typing import Optional, Tuple

import httpx

from app.config import settings

logger = logging.getLogger("exprex.mail")


def _bool(val, default: bool = False) -> bool:
    if val is None:
        return default
    return str(val).strip().lower() in ("1", "true", "yes", "on")


def _from_header() -> str:
    return (getattr(settings, "MAIL_FROM", None) or "Exprex <noreply@exprex.local>").strip()


def _parse_from(header: str) -> Tuple[str, str]:
    """Retourne (name, email) depuis 'Name <email@x.com>' ou 'email@x.com'."""
    header = (header or "").strip()
    m = re.match(r"^(.*?)\s*<([^>]+)>$", header)
    if m:
        name = m.group(1).strip().strip('"') or "Exprex"
        email = m.group(2).strip()
        return name, email
    if "@" in header:
        return "Exprex", header
    return "Exprex", "noreply@exprex.local"


def _brevo_api_key() -> str:
    return (getattr(settings, "BREVO_API_KEY", None) or "").strip()


def _send_brevo_api(
    *,
    to: str,
    subject: str,
    text_body: str,
    html_body: Optional[str],
) -> bool:
    key = _brevo_api_key()
    if not key:
        return False

    name, from_email = _parse_from(_from_header())
    payload = {
        "sender": {"name": name, "email": from_email},
        "to": [{"email": to}],
        "subject": subject,
        "textContent": text_body or "",
    }
    if html_body:
        payload["htmlContent"] = html_body

    try:
        with httpx.Client(timeout=20.0) as client:
            r = client.post(
                "https://api.brevo.com/v3/smtp/email",
                headers={
                    "api-key": key,
                    "accept": "application/json",
                    "content-type": "application/json",
                },
                json=payload,
            )
        if r.status_code in (200, 201, 202):
            logger.info("mail Brevo API → %s (%s)", to, subject)
            return True
        logger.error(
            "Brevo API HTTP %s: %s",
            r.status_code,
            (r.text or "")[:500],
        )
        return False
    except Exception as e:
        logger.exception("échec Brevo API: %s", e)
        return False


def _send_smtp(
    *,
    to: str,
    subject: str,
    text_body: str,
    html_body: Optional[str],
) -> bool:
    host = (getattr(settings, "SMTP_HOST", None) or "").strip()
    if not host:
        return False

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
            with smtplib.SMTP_SSL(host, port, timeout=20, context=context) as smtp:
                if user:
                    smtp.login(user, password)
                smtp.send_message(msg)
        else:
            with smtplib.SMTP(host, port, timeout=20) as smtp:
                smtp.ehlo()
                if use_tls:
                    context = ssl.create_default_context()
                    smtp.starttls(context=context)
                    smtp.ehlo()
                if user:
                    smtp.login(user, password)
                smtp.send_message(msg)
        logger.info("mail SMTP → %s (%s)", to, subject)
        return True
    except Exception as e:
        logger.exception("échec SMTP: %s", e)
        return False


def send_email_sync(
    *,
    to: str,
    subject: str,
    text_body: str,
    html_body: Optional[str] = None,
) -> bool:
    to = (to or "").strip()
    if not to or "@" not in to:
        logger.error("destinataire invalide: %r", to)
        return False

    debug = _bool(getattr(settings, "MAIL_DEBUG", False))
    if debug:
        logger.info("[Exprex Mail DEBUG] to=%s subject=%s\n%s", to, subject, text_body)
        print(
            f"\n========== Exprex Mail DEBUG ==========\n"
            f"À: {to}\nSujet: {subject}\n\n{text_body}\n"
            f"=======================================\n"
        )
        return True

    # 1) Brevo HTTP API (recommandé Vercel)
    if _brevo_api_key():
        if _send_brevo_api(
            to=to, subject=subject, text_body=text_body, html_body=html_body
        ):
            return True
        logger.warning("Brevo API a échoué, tentative SMTP…")

    # 2) SMTP
    if _send_smtp(to=to, subject=subject, text_body=text_body, html_body=html_body):
        return True

    # 3) Rien configuré
    host = (getattr(settings, "SMTP_HOST", None) or "").strip()
    if not _brevo_api_key() and not host:
        logger.error(
            "Aucun canal mail: définir BREVO_API_KEY ou SMTP_HOST/SMTP_USER/SMTP_PASSWORD"
        )
    return False


async def send_email(
    *,
    to: str,
    subject: str,
    text_body: str,
    html_body: Optional[str] = None,
) -> bool:
    return send_email_sync(
        to=to, subject=subject, text_body=text_body, html_body=html_body
    )


def otp_email_content(
    *, code: str, minutes: int, app_name: str = "Exprex"
) -> tuple[str, str, str]:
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
