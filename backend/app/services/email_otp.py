"""
Logique OTP e-mail (génération, hash, rate-limit, validation).

Pratiques modernes :
- code 6 chiffres cryptographiquement aléatoire
- stockage uniquement du hash (sha256 + pepper)
- expiration courte (10 min)
- max 5 tentatives puis invalidation
- cooldown renvoi (60 s)
- blocage domaines jetables (optionnel)
"""
from __future__ import annotations

import hashlib
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional, Set, Tuple

from sqlalchemy.orm import Session

from app.config import settings
from app.models.email_verification import EmailVerification
from app.models.user import User
from app.services.mail import otp_email_content, send_email

# Domaines jetables courants (liste courte — extensible via env)
_DEFAULT_DISPOSABLE = {
    "mailinator.com", "guerrillamail.com", "tempmail.com", "10minutemail.com",
    "yopmail.com", "trashmail.com", "getnada.com", "temp-mail.org",
    "fakeinbox.com", "sharklasers.com", "discard.email", "maildrop.cc",
}


def _pepper() -> str:
    return getattr(settings, "OTP_PEPPER", None) or getattr(settings, "SECRET_KEY", "exprex") or "exprex"


def _ttl_seconds() -> int:
    return int(getattr(settings, "OTP_TTL_SECONDS", 600) or 600)


def _resend_cooldown() -> int:
    return int(getattr(settings, "OTP_RESEND_COOLDOWN_SECONDS", 60) or 60)


def _max_attempts() -> int:
    return int(getattr(settings, "OTP_MAX_ATTEMPTS", 5) or 5)


def _disposable_domains() -> Set[str]:
    extra = getattr(settings, "MAIL_DISPOSABLE_DOMAINS", "") or ""
    domains = set(_DEFAULT_DISPOSABLE)
    for d in extra.split(","):
        d = d.strip().lower()
        if d:
            domains.add(d)
    return domains


def is_disposable_email(email: str) -> bool:
    try:
        domain = email.split("@", 1)[1].lower().strip()
    except IndexError:
        return True
    return domain in _disposable_domains()


def hash_code(code: str) -> str:
    raw = f"{code}:{_pepper()}".encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def generate_code(digits: int = 6) -> str:
    # secrets : CSPRNG (équivalent moderne des OTP bancaires / Auth0 / Clerk)
    upper = 10 ** digits
    n = secrets.randbelow(upper)
    return str(n).zfill(digits)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def seconds_until_resend(row: Optional[EmailVerification]) -> int:
    if not row or not row.last_sent_at:
        return 0
    last = row.last_sent_at
    if last.tzinfo is None:
        last = last.replace(tzinfo=timezone.utc)
    elapsed = (_utcnow() - last).total_seconds()
    left = _resend_cooldown() - int(elapsed)
    return max(0, left)


async def issue_and_send(
    db: Session,
    *,
    user: User,
    purpose: str = "signup",
    force_email: Optional[str] = None,
) -> Tuple[EmailVerification, str, int]:
    """
    Crée un OTP, invalide les anciens non consommés, envoie l'e-mail.
    Retourne (row, code_clair, expires_in_seconds).
    """
    email = (force_email or user.email or "").strip().lower()
    if not email or "@" not in email:
        raise ValueError("Adresse e-mail invalide")

    if is_disposable_email(email):
        raise ValueError(
            "Les adresses e-mail temporaires ne sont pas acceptées. "
            "Utilisez une boîte mail personnelle ou professionnelle."
        )

    # Dernier challenge actif pour cooldown
    existing = (
        db.query(EmailVerification)
        .filter(
            EmailVerification.user_id == user.id,
            EmailVerification.purpose == purpose,
            EmailVerification.is_consumed.is_(False),
        )
        .order_by(EmailVerification.created_at.desc())
        .first()
    )
    wait = seconds_until_resend(existing)
    if wait > 0:
        raise ValueError(f"Veuillez patienter {wait} s avant de renvoyer un code.")

    # Invalider les anciens
    if existing:
        existing.is_consumed = True

    code = generate_code(6)
    ttl = _ttl_seconds()
    row = EmailVerification(
        id=f"ev_{uuid.uuid4().hex[:12]}",
        user_id=user.id,
        email=email,
        code_hash=hash_code(code),
        purpose=purpose,
        attempts=0,
        max_attempts=_max_attempts(),
        is_consumed=False,
        expires_at=_utcnow() + timedelta(seconds=ttl),
        last_sent_at=_utcnow(),
    )
    db.add(row)
    db.commit()
    db.refresh(row)

    subject, text, html = otp_email_content(code=code, minutes=max(1, ttl // 60))
    ok = await send_email(to=email, subject=subject, text_body=text, html_body=html)
    if not ok:
        raise RuntimeError("Échec d'envoi de l'e-mail. Réessayez plus tard.")

    return row, code, ttl


def verify_code(
    db: Session,
    *,
    user: User,
    code: str,
    purpose: str = "signup",
    email: Optional[str] = None,
) -> User:
    """Valide le code. Lève ValueError si invalide / expiré / trop de tentatives."""
    code = (code or "").strip().replace(" ", "")
    if not code.isdigit() or len(code) < 6:
        raise ValueError("Code invalide")

    target_email = (email or user.email or "").strip().lower()

    row = (
        db.query(EmailVerification)
        .filter(
            EmailVerification.user_id == user.id,
            EmailVerification.purpose == purpose,
            EmailVerification.is_consumed.is_(False),
            EmailVerification.email == target_email,
        )
        .order_by(EmailVerification.created_at.desc())
        .first()
    )
    if not row:
        raise ValueError("Aucun code actif. Demandez un nouveau code.")

    exp = row.expires_at
    if exp.tzinfo is None:
        exp = exp.replace(tzinfo=timezone.utc)
    if _utcnow() > exp:
        row.is_consumed = True
        db.commit()
        raise ValueError("Code expiré. Demandez un nouveau code.")

    if (row.attempts or 0) >= (row.max_attempts or _max_attempts()):
        row.is_consumed = True
        db.commit()
        raise ValueError("Trop de tentatives. Demandez un nouveau code.")

    if hash_code(code) != row.code_hash:
        row.attempts = (row.attempts or 0) + 1
        db.commit()
        left = (row.max_attempts or _max_attempts()) - row.attempts
        raise ValueError(f"Code incorrect. Tentatives restantes : {max(0, left)}")

    # Succès
    row.is_consumed = True
    row.attempts = (row.attempts or 0) + 1

    # Marquer l'utilisateur vérifié (colonnes additives)
    if hasattr(user, "email_verified"):
        user.email_verified = True
    if hasattr(user, "email_verified_at"):
        user.email_verified_at = _utcnow()

    db.commit()
    db.refresh(user)
    return user
