"""
Endpoints vérification e-mail (OTP).

  POST /api/auth/email/send-code
  POST /api/auth/email/verify
  GET  /api/auth/email/status
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.routers.auth import get_current_user
from app.models.user import User
from app.models.email_verification import EmailVerification
from app.schemas.email_verification import (
    SendCodeIn,
    SendCodeOut,
    VerifyCodeIn,
    VerifyCodeOut,
    EmailStatusOut,
)
from app.services import email_otp
from app.config import settings

router = APIRouter(prefix="/api/auth/email", tags=["email-verification"])


@router.get("/status", response_model=EmailStatusOut)
def email_status(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    verified = bool(getattr(user, "email_verified", False))
    row = (
        db.query(EmailVerification)
        .filter(
            EmailVerification.user_id == user.id,
            EmailVerification.purpose == "signup",
            EmailVerification.is_consumed.is_(False),
        )
        .order_by(EmailVerification.created_at.desc())
        .first()
    )
    return EmailStatusOut(
        email=user.email,
        email_verified=verified,
        can_resend_in_seconds=email_otp.seconds_until_resend(row),
    )


@router.post("/send-code", response_model=SendCodeOut)
async def send_code(
    payload: SendCodeIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        row, code, ttl = await email_otp.issue_and_send(
            db,
            user=user,
            purpose=payload.purpose or "signup",
            force_email=str(payload.email) if payload.email else None,
        )
    except ValueError as e:
        raise HTTPException(400, str(e))
    except RuntimeError as e:
        raise HTTPException(502, str(e))

    debug_code = None
    if getattr(settings, "DEBUG", False) or getattr(settings, "MAIL_DEBUG", False):
        if (getattr(settings, "MAIL_PROVIDER", "console") or "console") == "console":
            debug_code = code

    return SendCodeOut(
        ok=True,
        message="Code envoyé. Vérifiez votre boîte e-mail (et les spams).",
        expires_in_seconds=ttl,
        can_resend_in_seconds=email_otp._resend_cooldown(),
        debug_code=debug_code,
    )


@router.post("/verify", response_model=VerifyCodeOut)
def verify(
    payload: VerifyCodeIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        updated = email_otp.verify_code(
            db,
            user=user,
            code=payload.code,
            purpose=payload.purpose or "signup",
            email=str(payload.email) if payload.email else None,
        )
    except ValueError as e:
        raise HTTPException(400, str(e))

    return VerifyCodeOut(
        ok=True,
        email_verified=bool(getattr(updated, "email_verified", True)),
        message="Adresse e-mail vérifiée avec succès.",
    )
